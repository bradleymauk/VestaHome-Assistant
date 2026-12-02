"""Strict actual connected rotation requests using disposable authority/storage and fake I/O."""

import asyncio
import unittest
from uuid import uuid4

from custom_components.vestahome.connected_rotation_host import ConnectedRotationHost
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.rotation_json import to_data
from tests import test_connected_rotation_host as fixture
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_shared_settings import BOARD


class RotationPublicationTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    async def test_color_field_prepare_and_direct_host_start_refuse_without_dispatch(self):
        from dataclasses import replace
        from uuid import UUID

        from custom_components.vestahome.domain.connected_access import COLOR_FIELD
        from custom_components.vestahome.domain.rotations import BoardRotation

        definition, access, _ = await self.rotation()
        invalid = BoardRotation(
            tuple(replace(entry, board_id=UUID(COLOR_FIELD)) for entry in definition.entries)
        )
        with self.assertRaisesRegex(LibraryError, "invalid_publication"):
            await self.api(
                "alice",
                "rotation_publish_prepare",
                operation=str(uuid4()),
                target=BOARD,
                name="Forbidden",
                definition=to_data(invalid),
            )
        with self.assertRaisesRegex(LibraryError, "unavailable_rotation_source"):
            await self.library.connected_rotations.start(
                access, BOARD, invalid, "Forbidden", str(uuid4()), live
            )
        self.assertEqual(self.sends, [])

    loop_factory = PollingWorkerLoop
    worker = fixture.ConnectedRotationTests.worker
    send = fixture.ConnectedRotationTests.send
    rotation = fixture.ConnectedRotationTests.rotation

    async def asyncSetUp(self):
        await fixture.ConnectedRotationTests.asyncSetUp(self)
        from functools import partial
        from types import SimpleNamespace

        from custom_components.vestahome.shared_settings_host import SharedSettingsHost
        from custom_components.vestahome.shared_settings_store import SharedSettingsStore
        from tests.test_shared_settings import BOARDS, ZONES, profile_state

        previous = self.library.shared_settings.host
        value = await previous.read(live)
        await previous.stop()
        settings = profile_state(value)
        store = SharedSettingsStore(self.directory / "rotation-shared-settings", settings.context)
        await self.worker(partial(store.initialize, settings, BOARDS, ZONES))
        self.library.shared_settings = SimpleNamespace(
            host=SharedSettingsHost(store, self.worker), zones=ZONES
        )
        self.library.connected_schedules.settings = self.library.shared_settings

    async def api(self, actor, op, **values):
        values["collection"] = (await self.send(actor, "policy"))["collection"]
        return await self.send(actor, op, **values)

    async def prepare_rotation(self, actor="alice", *, identity=None):
        self.library.connected_rotations.clock = lambda: self.now
        definition, _, _ = await self.rotation(actor)
        return await self.api(
            actor,
            "rotation_publish_prepare",
            operation=str(identity or uuid4()),
            target=BOARD,
            name="Synthetic rotation",
            definition=to_data(definition),
        )

    async def execute_rotation(self, prepared, actor="alice", confirmed=False):
        return await self.api(
            actor,
            "rotation_publish_execute",
            operation=prepared["operation"],
            permit=prepared["permit"],
            confirmed=confirmed,
        )

    async def test_rotation_history_retains_occurrence_saver_after_source_deletion(self):
        from functools import partial
        from uuid import UUID

        host = self.library.connected_rotations
        host.clock = lambda: self.now
        definition, access, source = await self.rotation()
        run = await host.start(access, BOARD, definition, "Synthetic", str(uuid4()), live)
        await self.worker(partial(self.execute, "alice", "delete", self.item_arguments(source)))
        current = await host.call(host.store.original, UUID(str(run.id)))
        history = await self.api(
            "alice",
            "rotation_history_get",
            identity=str(run.id),
            revision=str(current.revision),
            cursor=0,
        )
        self.assertEqual(history["record"]["last_savers"], [source["last_saver"]])

    async def test_confirmed_rotation_delivery_feed_is_idempotent_and_separate_from_history(self):
        baseline = await self.api(
            "alice", "rotation_deliveries", after=None, epoch=None, token=None
        )
        prepared = await self.prepare_rotation()
        await self.execute_rotation(prepared)
        await self.execute_rotation(prepared)
        query = dict(after=baseline["position"], epoch=baseline["epoch"], token=baseline["token"])
        page = await self.api("alice", "rotation_deliveries", **query)
        self.assertFalse(page["gap"])
        self.assertFalse(page["more"])
        self.assertEqual(page["position"], baseline["position"] + 1)
        self.assertEqual(len(page["deliveries"]), 1)
        self.assertEqual(page["deliveries"][0]["run"], prepared["operation"])
        self.assertTrue(page["deliveries"][0]["first"])
        self.assertEqual(await self.api("alice", "rotation_deliveries", **query), page)
        reset = await self.api("alice", "rotation_deliveries", **(query | {"epoch": str(uuid4())}))
        self.assertTrue(reset["gap"])
        self.assertEqual(reset["deliveries"], [])

    async def test_prepare_does_not_send_and_execute_is_one_use_on_the_actual_host(self):
        self.assertEqual((await self.send("alice", "policy"))["rotation_execution"], 1)
        capability = await self.api("alice", "rotation_execution")
        self.assertEqual(capability["format"], 1)
        self.assertTrue(capability["publication"])
        self.assertTrue(capability["scheduling"])
        prepared = await self.prepare_rotation()
        self.assertEqual(self.sends, [])
        first, second = await asyncio.gather(
            self.execute_rotation(prepared), self.execute_rotation(prepared)
        )
        self.assertIn(first["state"], {"publishing", "running"})
        self.assertIn(second["state"], {"publishing", "running"})
        self.assertEqual(len(self.sends), 1)
        original = await self.api(
            "alice", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["acknowledged_slots"], 1)
        self.assertEqual(original["state"], "active")

    async def test_expired_permit_reports_known_no_dispatch_and_never_starts(self):
        ticks = [0]
        self.library.connected_rotations.publications.context.timer = lambda: ticks[0]
        prepared = await self.prepare_rotation()
        ticks[0] = 31
        result = await self.execute_rotation(prepared)
        self.assertEqual(result["state"], "expired")
        self.assertEqual(self.sends, [])

    async def test_legacy_single_board_execute_cannot_consume_rotation_permit(self):
        prepared = await self.prepare_rotation()
        result = await self.api(
            "alice",
            "publish_execute",
            operation=prepared["operation"],
            permit=prepared["permit"],
            confirmed=True,
        )
        self.assertIsNone(result)
        self.assertEqual(self.sends, [])
        result = await self.execute_rotation(prepared)
        self.assertEqual(result["state"], "running")

    async def test_foreign_run_requires_confirmation_and_stale_review_cannot_override_successor(
        self,
    ):
        first = await self.prepare_rotation()
        await self.execute_rotation(first)
        peer = await self.prepare_rotation("bob")
        self.assertEqual(peer["active_run"], first["operation"])
        with self.assertRaises(LibraryError):
            await self.execute_rotation(peer, "bob", False)
        self.assertEqual(len(self.sends), 1)
        successor = await self.prepare_rotation()
        await self.execute_rotation(successor)
        refused = await self.execute_rotation(peer, "bob", True)
        self.assertEqual(refused["state"], "blocked")
        self.assertEqual(len(self.sends), 2)
        current = await self.api(
            "alice", "rotation_publish_original", operation=successor["operation"]
        )
        self.assertEqual(current["state"], "active")

    async def test_review_cannot_override_a_single_publish_that_replaced_the_run(self):
        from custom_components.vestahome.domain.message import LogicalMessage
        from custom_components.vestahome.publication_scope import (
            PUBLICATION_SCOPE,
            PublicationScope,
        )

        first = await self.prepare_rotation()
        await self.execute_rotation(first)
        peer = await self.prepare_rotation("bob")
        _, access, _ = await self.rotation()
        token = PUBLICATION_SCOPE.set(PublicationScope(access))
        try:
            await self.library.connected_rotations.publish_single(
                self.target,
                lambda: self.target.async_publish(LogicalMessage.blank(), admission=live),
                admission=live,
            )
        finally:
            PUBLICATION_SCOPE.reset(token)
        result = await self.execute_rotation(peer, "bob", True)
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(len(self.sends), 2)

    async def test_no_original_cannot_hide_a_retained_pre_admission_publisher(self):
        owner = self.library.connected_rotations
        prepared = await self.prepare_rotation()
        original_start = owner.start
        entered, release = asyncio.Event(), asyncio.Event()

        async def waiting(*args, **options):
            entered.set()
            await release.wait()
            return await original_start(*args, **options)

        owner.start = waiting
        task = asyncio.create_task(self.execute_rotation(prepared))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            with self.assertRaisesRegex(LibraryError, "publication_in_progress"):
                await self.api(
                    "alice", "rotation_publish_original", operation=prepared["operation"]
                )
        finally:
            release.set()
            await task
        self.assertEqual(len(self.sends), 1)

    async def test_shutdown_cancels_and_drains_a_retained_publisher_before_run_admission(self):
        owner = self.library.connected_rotations
        prepared = await self.prepare_rotation()
        entered = asyncio.Event()

        async def waiting(*_args, **_options):
            entered.set()
            await asyncio.Event().wait()

        owner.start = waiting
        task = asyncio.create_task(self.execute_rotation(prepared))
        async with asyncio.timeout(2):
            await entered.wait()
        await self.library.async_stop(None)
        with self.assertRaises(LibraryError):
            await task
        self.assertEqual(self.sends, [])
        self.assertEqual(self.library.service.state, "closed")
        self.assertIsNone(self.library.error)

    async def test_confirmed_other_group_override_replaces_only_the_reviewed_run(self):
        first = await self.prepare_rotation()
        await self.execute_rotation(first)
        peer = await self.prepare_rotation("bob")
        result = await self.execute_rotation(peer, "bob", True)
        self.assertEqual(result["state"], "running")
        self.assertEqual(len(self.sends), 2)
        original = await self.api(
            "alice", "rotation_publish_original", operation=first["operation"]
        )
        self.assertEqual(original["state"], "replaced")

    async def test_uncertain_original_acknowledgement_is_owned_revision_bound_and_sends_nothing(
        self,
    ):
        prepared = await self.prepare_rotation()
        self.uncertain = True
        result = await self.execute_rotation(prepared)
        self.assertEqual(result["state"], "uncertain")
        original = await self.api(
            "alice", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["state"], "uncertain")
        discovered = await self.api("alice", "rotation_publish_pending", target=BOARD)
        self.assertEqual(discovered, original)
        self.assertNotIn("definition", discovered)
        self.assertNotIn("permit", discovered)
        self.assertIsNone(await self.api("bob", "rotation_publish_pending", target=BOARD))
        with self.assertRaises(LibraryError):
            await self.api("admin", "rotation_publish_original", operation=prepared["operation"])
        with self.assertRaises(LibraryError):
            await self.api(
                "alice",
                "rotation_publish_acknowledge",
                operation=prepared["operation"],
                revision=str(int(original["revision"]) + 1),
                confirmed=True,
            )
        acknowledged = await self.api(
            "alice",
            "rotation_publish_acknowledge",
            operation=prepared["operation"],
            revision=original["revision"],
            confirmed=True,
        )
        self.assertEqual(acknowledged["state"], "acknowledged")
        self.assertEqual(len(self.sends), 1)

    async def test_reopened_host_reads_durable_original_without_replaying(self):
        prepared = await self.prepare_rotation()
        await self.execute_rotation(prepared)
        previous = self.library.connected_rotations
        await previous.close()
        reopened = ConnectedRotationHost(
            self.library.connected_library, self.library.scheduler.resolve, clock=lambda: self.now
        )
        self.library.connected_rotations = reopened
        self.library.scheduler.start_rotation = reopened.start_scheduled
        self.library.scheduler.rotation_tick = reopened.tick
        original = await self.api(
            "alice", "rotation_publish_original", operation=prepared["operation"]
        )
        self.assertEqual(original["state"], "interrupted")
        self.assertEqual(original["acknowledged_slots"], 1)
        self.assertEqual(len(self.sends), 1)
        self.assertIsNone(await self.execute_rotation(prepared))
        self.assertEqual(len(self.sends), 1)

    async def test_peer_private_source_and_malformed_ack_are_refused_without_poisoning_storage(
        self,
    ):
        self.library.connected_rotations.clock = lambda: self.now
        definition, _, _ = await self.rotation("alice", private=True)
        with self.assertRaises(LibraryError):
            await self.api(
                "admin",
                "rotation_publish_prepare",
                operation=str(uuid4()),
                target=BOARD,
                name="Forbidden",
                definition=to_data(definition),
            )
        with self.assertRaises(LibraryError):
            await self.api(
                "alice",
                "rotation_publish_acknowledge",
                operation=str(uuid4()),
                revision="9" * 200,
                confirmed=True,
            )
        self.assertEqual(self.library.service.state, "ready")
        self.assertEqual(self.sends, [])


class RotationDeliveryRetentionTests(unittest.TestCase):
    def test_current_delivery_cursor_skips_anchor_and_page_reads(self):
        from contextlib import closing
        from sqlite3 import connect
        from types import SimpleNamespace

        from custom_components.vestahome import rotation_delivery_feed as feed

        with closing(connect(":memory:")) as database:
            feed.append(database, SimpleNamespace(id=uuid4(), name="Synthetic rotation", slots=()))
            baseline = feed.read(database, {"after": None})
            query = dict(
                after=baseline["position"], epoch=baseline["epoch"], token=baseline["token"]
            )
            statements = []
            database.set_trace_callback(statements.append)
            self.assertEqual(feed.read(database, query), baseline)
            self.assertEqual(len([sql for sql in statements if sql.startswith("SELECT")]), 3)
            for override in (
                {"token": str(uuid4())},
                {"epoch": str(uuid4())},
                {"after": baseline["position"] + 1},
            ):
                self.assertEqual(feed.read(database, query | override), baseline | {"gap": True})

    def test_retention_gap_keeps_all_available_pages_and_store_forks_reset(self):
        from contextlib import closing
        from sqlite3 import connect
        from types import SimpleNamespace

        from custom_components.vestahome import rotation_delivery_feed as feed

        with closing(connect(":memory:")) as database:
            baseline = feed.read(database, {"after": None})
            run = SimpleNamespace(id=uuid4(), name="Synthetic rotation", slots=())
            for _ in range(feed.WINDOW + 2):
                feed.append(database, run)
            feed.validate(database)
            query = dict(after=0, epoch=baseline["epoch"], token=baseline["token"])
            page = feed.read(database, query)
            self.assertTrue(page["gap"])
            self.assertTrue(page["more"])
            self.assertEqual(page["deliveries"][0]["position"], 3)
            self.assertEqual(len(page["deliveries"]), feed.PAGE)
            query.update(after=page["position"], token=page["token"])
            following = feed.read(database, query)
            self.assertFalse(following["gap"])
            self.assertEqual(following["deliveries"][0]["position"], page["position"] + 1)
            fork = feed.read(database, query | {"token": str(uuid4())})
            self.assertTrue(fork["gap"])
            self.assertEqual(fork["deliveries"], [])
