"""Socket-free invalidation limits, lifecycle and real post-commit evidence."""

import asyncio
import contextvars
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.refresh_changes import RefreshChanges, changed
from custom_components.vestahome.refresh_observation import RefreshObservation, requested_scopes
from tests import test_connected_library_host as host_fixture
from tests.test_connected_library import ConnectedLibraryFixture
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class ObservationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        self.events, self.released = [], []
        self.allowed = True
        self.connection = SimpleNamespace(
            subscriptions={}, send_event=lambda *args: self.events.append(args)
        )

        async def authorize():
            if not self.allowed:
                raise ValueError("synthetic-private")

        self.stream = RefreshObservation(
            self.connection,
            17,
            frozenset({"library", "boards"}),
            authorize,
            lambda: self.released.append(True),
        )
        self.connection.subscriptions[17] = self.stream
        self.addCleanup(self.stream.close)

    async def settle(self):
        if self.stream.task is not None:
            await self.stream.task

    async def test_initial_event_and_ack_coalesce_bounded_dirty_scopes(self):
        self.stream.signal({"library", "boards"})
        await self.settle()
        self.assertEqual(
            self.events,
            [(17, dict(version=1, subscription=17, sequence="1", scopes=["boards", "library"]))],
        )
        for _ in range(1000):
            self.stream.signal({"library", "history"})
        await self.settle()
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.stream.dirty, {"library"})
        self.stream.acknowledge("1")
        await self.settle()
        self.assertEqual(self.events[-1][1]["scopes"], ["library"])
        self.assertEqual(self.events[-1][1]["sequence"], "2")

    async def test_authority_terminal_bypasses_outstanding_event_once(self):
        self.stream.signal({"boards"})
        await self.settle()
        self.allowed = False
        self.stream.signal({"library"})
        await self.settle()
        self.stream.terminal("unavailable")
        self.assertEqual(len(self.events), 2)
        self.assertEqual(
            self.events[-1][1],
            dict(version=1, subscription=17, closed=True, reason="authority_changed"),
        )
        self.assertEqual(self.released, [True])
        self.assertEqual(self.connection.subscriptions, {})

    async def test_display_changes_only_wake_display_subscribers(self):
        self.stream.signal({"display"})
        self.assertIsNone(self.stream.task)
        self.stream.scopes = requested_scopes(["display"])
        self.stream.dirty.clear()
        self.stream.signal({"display"})
        await self.settle()
        self.assertEqual(self.events[-1][1]["scopes"], ["display"])

    async def test_disconnect_during_authority_await_cannot_deliver_or_cancel_owner(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def delayed():
            entered.set()
            await release.wait()

        self.stream.authorize = delayed
        self.stream.signal({"library"})
        await entered.wait()
        self.stream()
        release.set()
        await self.settle()
        self.assertEqual(self.events, [])
        self.assertEqual(self.released, [True])

    async def test_socket_disconnect_leaves_neighbor_subscription_for_ha_cleanup(self):
        principal_key = object()
        self.connection.subscriptions[principal_key] = lambda: self.released.append("retired")

        def cleanup():
            self.connection.subscriptions.pop(principal_key, None)
            self.released.append("released")

        self.stream.cleanup = cleanup
        for key, unsubscribe in list(self.connection.subscriptions.items()):
            unsubscribe()
            del self.connection.subscriptions[key]

        self.assertFalse(self.stream.active)
        self.assertEqual(self.released, ["retired"])
        self.assertEqual(self.connection.subscriptions, {})
        await asyncio.sleep(0)
        self.assertEqual(self.released, ["retired", "released"])

    async def test_dirty_changes_during_authority_read_are_not_lost(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def delayed():
            entered.set()
            await release.wait()

        self.stream.authorize = delayed
        self.stream.dirty.clear()
        self.stream.signal({"library"})
        await entered.wait()
        self.stream.signal({"boards"})
        release.set()
        await self.settle()
        self.assertEqual(self.events[0][1]["scopes"], ["boards", "library"])

    async def test_stream_does_not_inherit_private_caller_context(self):
        private = contextvars.ContextVar("private", default=None)
        seen = []

        async def authorize():
            seen.append(private.get())

        self.stream.authorize = authorize
        token = private.set("synthetic-private")
        try:
            self.stream.signal({"library"})
        finally:
            private.reset(token)
        await self.settle()
        self.assertEqual(seen, [None])

    async def test_bad_stale_and_duplicate_acks_cannot_release_backpressure(self):
        self.stream.signal({"library"})
        await self.settle()
        for value in (None, 1, "0", "01", "2", "synthetic-private"):
            with self.assertRaises(ValueError):
                self.stream.acknowledge(value)
        self.assertTrue(self.stream.outstanding)
        self.stream.acknowledge("1")
        with self.assertRaises(ValueError):
            self.stream.acknowledge("1")
        await self.settle()

    def test_strict_scope_list_cannot_claim_identity_or_unbounded_domains(self):
        for value in (None, [], ["library", "library"], ["private"], [1], "library"):
            with self.assertRaises(ValueError):
                requested_scopes(value)
        self.assertEqual(requested_scopes(["library"]), {"library"})

    async def test_thread_storm_has_one_scheduled_callback_and_five_bits(self):
        library = SimpleNamespace(
            service=SimpleNamespace(_repository=object(), _history=None, _schedules=None),
            connected_library=None,
            shared_settings=None,
        )
        hub = RefreshChanges(library)
        hub.bind_sources = lambda: None
        seen = []
        remove = hub.add(seen.append)

        def storm():
            for _ in range(10000):
                hub.notify(("library", "history", "synthetic-private"))

        thread = threading.Thread(target=storm)
        thread.start()
        thread.join()
        self.assertEqual(hub.dirty, {"library", "history"})
        await asyncio.sleep(0)
        self.assertEqual(seen, [frozenset({"library", "history"})])
        remove()
        hub.close()
        hub.notify(("boards",))
        await asyncio.sleep(0)
        self.assertEqual(len(seen), 1)

    def test_retired_loop_does_not_escape_to_native_dispatcher_argument_logging(self):
        hub = RefreshChanges(None)
        hub.listeners.add(lambda _scopes: None)
        hub.loop = SimpleNamespace(
            call_soon_threadsafe=lambda _callback: (_ for _ in ()).throw(
                RuntimeError("synthetic-private")
            )
        )
        with self.assertLogs("custom_components.vestahome.refresh_changes", level="ERROR") as logs:
            hub.notify(("boards",))
        self.assertNotIn("synthetic-private", repr(logs.output))
        self.assertFalse(hub.scheduled)


class RefreshCommitTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    worker = host_fixture.ConnectedLibraryHostTests.worker
    send = host_fixture.ConnectedLibraryHostTests.send

    async def asyncSetUp(self):
        await host_fixture.ConnectedLibraryHostTests.asyncSetUp(self)
        self.repository = self.library.connected_library.repository
        self.changes = []
        self.remove = self.library.refresh_changes.add(self.changes.append)
        self.addCleanup(self.remove)

    async def test_real_commit_signals_but_fresh_authorized_reads_do_not_loop(self):
        await self.send("alice", "policy")
        await asyncio.sleep(0)
        self.assertEqual(self.changes, [])
        item = await self.worker(self.create)
        await asyncio.sleep(0)
        self.assertEqual(self.changes, [frozenset({"library"})])
        self.changes.clear()
        await self.send("alice", "get", identity=item["id"])
        await self.send("alice", "policy")
        await asyncio.sleep(0)
        self.assertEqual(self.changes, [])

    async def test_capabilities_only_advertise_composed_live_owners(self):
        policy = await self.send("alice", "policy")
        self.assertNotIn("observation_version", policy)
        self.assertNotIn("physical_import_version", policy)
        self.assertNotIn("native_board_edit_version", policy)
        self.library.refresh_changes.enabled = True
        self.library.physical_board_import = object()
        self.library.native_board_edit = object()
        policy = await self.send("alice", "policy")
        for capability in (
            "observation_version",
            "physical_import_version",
            "native_board_edit_version",
        ):
            self.assertEqual(policy[capability], 1)

    async def test_rolled_back_mutation_emits_no_successful_commit_signal(self):
        def failed(_connection):
            raise OSError("synthetic-private")

        with patch.object(self.repository, "_before_commit", failed):
            with self.assertRaises(ValueError):
                await self.worker(self.create)
        await asyncio.sleep(0)
        self.assertEqual(self.changes, [])

    async def test_actual_role_store_change_notifies_policy_views_without_values(self):
        await self.worker(
            lambda: self.roles.change(
                self.roles.read()["revision"],
                lambda _value: None,
                lambda: None,
            )
        )
        await asyncio.sleep(0)
        self.assertEqual(
            self.changes,
            [
                frozenset(
                    {
                        "library",
                        "schedules",
                        "history",
                        "boards",
                        "computers",
                        "note_library",
                        "note_history",
                        "note_schedules",
                        "note_current",
                    }
                )
            ],
        )
        self.assertNotIn("alice", repr(self.changes))

    async def test_listener_failure_does_not_relabel_a_committed_mutation(self):
        self.repository._refresh_notify = lambda _scopes: (_ for _ in ()).throw(
            ValueError("synthetic-private")
        )
        with self.assertLogs("custom_components.vestahome.refresh_changes", level="ERROR") as logs:
            item = await self.worker(self.create)
        self.assertIsNotNone(item["id"])
        self.assertNotIn("synthetic-private", repr(logs.output))
        changed(object(), "library")
