"""Peer lifecycle and fail-closed transport controls; no subprocess/HA/network."""

import base64
import json
import unittest
from datetime import UTC, datetime
from functools import partial
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_commit_fence import CommitFence
from tests import gateway_interop_recurring_rotation
from tests.gateway_interop_peer import Peer, interop_reply
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_scheduling import definition, request


class InteropDiagnosticTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_denial_identifies_only_the_check_and_never_the_private_value(self):
        class Denied:
            async def exchange(self, request):
                try:
                    raise ValueError(request["private"])
                except ValueError:
                    raise LibraryError("connected_unauthorized") from None

        result = await interop_reply(Denied(), {"private": "withheld"})
        self.assertEqual(result["error"], "unconfirmed")
        self.assertRegex(result["failure"], r"^connected_unauthorized:exchange:\d+:exchange:\d+$")


class InteropPeerTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        self.peer = Peer()
        self.ready = await self.peer.start()
        self.addAsyncCleanup(self.peer.close)

    async def check_current(self, scope, *, note, key="target"):
        current = None
        for op in ("target_current", "target_observed"):
            query = dict(version=2, op=op, target=scope[key], collection=scope["collection"])
            sent = base64.b64encode(json.dumps(query).encode()).decode()
            row = await self.peer.command(dict(op="exchange", payload=sent))
            value = json.loads(base64.b64decode(row["payload"]))["result"]
            self.assertEqual(value["target"], scope[key])
            self.assertEqual(value["message"]["rows"], 3 if note else 6)
            if current is not None:
                self.assertEqual(value, current)
            current = value
        return current

    async def test_provisioning_peer_reopens_the_persisted_board_binding(self):
        await self.peer.command(dict(op="settings-setup"))
        self.assertEqual(await self.peer.command(dict(op="provisioning-setup")), {"ready": True})
        self.assertEqual(await self.peer.command(dict(op="provisioning-reopen")), {"bound": True})

    async def test_virtual_note_schedule_peer_routes_passive_current_without_a_send(self):
        scope = await self.peer.command(dict(op="virtual-schedule-start", note=True))
        value = await self.check_current(scope, note=True)
        self.assertIn("revision", value["note"])
        self.assertEqual(self.peer.virtual_schedule.attempts, 0)

    async def test_physical_note_current_observation_does_not_poll(self):
        scope = await self.peer.command(dict(op="physical-note-setup"))
        await self.check_current(scope, note=True)
        self.peer.physical_note.target.async_request_refresh.assert_awaited_once()
        self.assertEqual(self.peer.physical_note.sends, [])

    async def test_both_flagship_current_observations_do_not_poll(self):
        scope = await self.peer.command(dict(op="flagship-setup"))
        for key, native in (("physical", "board-a"), ("virtual", "virtual-a")):
            await self.check_current(scope, note=False, key=key)
            self.peer.flagship.coordinators[native].async_request_refresh.assert_awaited_once()
        self.assertEqual(self.peer.flagship.sends, [])

    async def test_refused_recurring_commit_is_locatable_and_leaves_no_original(self):
        def decline(_fence):
            raise ApprovalError()

        fixture = gateway_interop_recurring_rotation.RecurringRotationFixture()
        self.addAsyncCleanup(fixture.close)
        setup = await fixture.start(self.peer.fixture.execute, False)
        scope = dict(version=2, collection=setup["collection"])
        page = await fixture.exchange(dict(scope, op="schedules"))
        fields = definition(setup["due"], "daily", setup["target"])
        fields["message"] = dict(version=1, kind="rotation", definition=setup["definition"])
        change = request(page, id=str(uuid4()), definition=fields)
        create = dict(
            scope, op="schedule_rotation_change", change=change, private=False, confirmed=False
        )
        with patch.object(CommitFence, "claim", decline):
            denied = await interop_reply(fixture, create)
        self.assertRegex(denied["failure"], r"^connected_unauthorized:commit:\d+:decline:\d+:")
        lookup = dict(
            scope, op="schedule_original", operation=change["request_id"], store_id=page["store_id"]
        )
        self.assertIsNone(await fixture.exchange(lookup))
        self.assertIsNone(fixture.worker_denial)
        self.assertEqual(await fixture.exchange(dict(scope, op="schedules")), page)
        self.assertEqual(fixture.attempts, 0)

    async def test_connected_setup_attaches_actual_role_bound_owner_once_without_granting_resume(
        self,
    ):
        setup = await self.peer.command({"op": "connected-setup"})
        self.assertIsNotNone(self.peer.library.connected_library)
        self.assertEqual(set(setup), {"collection", "first", "second", "hidden", "rotation"})
        with self.assertRaisesRegex(ValueError, "fixture_connected_already_initialized"):
            await self.peer.command({"op": "connected-setup"})
        request = dict(version=2, op="metadata_capabilities", collection=setup["collection"])
        denied = await self.peer.command(
            {"op": "exchange", "payload": base64.b64encode(json.dumps(request).encode()).decode()}
        )
        self.assertEqual(denied["error"], "unconfirmed")
        self.assertEqual(set(denied), {"error", "failure"})
        self.assertTrue(denied["failure"].startswith("GatewayAuthorizationError:"))

    async def test_unresumed_client_cannot_read_seeded_private_library(self):
        setup = await self.peer.command({"op": "connected-setup", "delta_boards": 0})
        before = await self.peer.fixture.execute(self.peer.library_digest)
        request = dict(version=2, op="get", identity=setup["hidden"])
        result = await self.peer.command(
            {"op": "exchange", "payload": base64.b64encode(json.dumps(request).encode()).decode()}
        )
        self.assertEqual(result["error"], "unconfirmed")
        self.assertEqual(set(result), {"error", "failure"})
        self.assertTrue(result["failure"].startswith("GatewayAuthorizationError:"))
        self.assertEqual(self.peer.counts, {"invalid": 1})
        self.assertEqual(await self.peer.fixture.execute(self.peer.library_digest), before)

    async def test_peer_delta_controls_are_bound_to_disposable_connected_fixture(self):
        setup = await self.peer.command({"op": "connected-setup", "delta_boards": 0})
        edited = await self.peer.command(
            dict(op="peer-library-edit", identity=setup["hidden"], revision="2", kind="rename")
        )
        self.assertEqual(edited["references"], [[setup["hidden"], "3"]])
        edited = await self.peer.command(
            dict(op="peer-library-edit", identity=setup["hidden"], revision="3", kind="tags")
        )
        self.assertEqual(edited["references"], [[setup["hidden"], "4"]])
        self.assertEqual(
            await self.peer.command({"op": "peer-library-fault", "kind": "history"}), {}
        )
        self.assertEqual(len(self.peer.library.connected_library.repository.peer_changes), 0)
        self.assertEqual(
            await self.peer.command({"op": "peer-library-fault", "kind": "authority"}), {}
        )
        with self.assertRaisesRegex(ValueError, "fixture_peer_edit"):
            await self.peer.command(
                dict(op="peer-library-edit", identity=setup["second"], revision="4", kind="unknown")
            )

    async def test_invalid_transport_and_unknown_control_cannot_mutate_or_repair(self):
        for value in (
            {"op": "exchange", "payload": "%%%"},
            {"op": "activate-production"},
            {"op": "exchange", "payload": base64.b64encode(b" " * (384 * 1024 + 1)).decode()},
        ):
            with self.assertRaises(ValueError):
                await self.peer.command(value)
        saved = await self.peer.command({"op": "inspect"})
        self.assertEqual(saved["counts"], {})
        self.assertTrue(saved["libraryPreserved"])
        self.assertNotIn("token", self.ready)

    async def test_edit_capture_uses_controlled_clock_even_when_time_does_not_advance(self):
        await self.peer.command({"op": "connected-setup", "delta_boards": 0})
        connected = self.peer.library.connected_library
        repository = connected.repository
        execute = self.peer.fixture.execute
        actor = ServerActor("other", "synthetic-other-user", "synthetic-other-token")

        def read(identity):
            return repository.query(
                connected.authority.capture(actor), {"op": "get", "identity": identity}
            )

        def set_clock(day):
            repository.now = lambda: datetime(2026, 10, day, tzinfo=UTC)

        await execute(partial(set_clock, 1))
        created = await self.peer.command({"op": "peer-library-create", "index": 1})
        identity, revision = created["references"][0]
        original = await execute(partial(read, identity))
        for day in (1, 2):
            await execute(partial(set_clock, day))
            result = await self.peer.command(
                dict(op="peer-library-edit", kind="edit", identity=identity, revision=revision)
            )
            next_revision = result["references"][0][1]
            self.assertEqual(int(next_revision), int(revision) + 1)
            revision = next_revision
            saved = await execute(partial(read, identity))
            self.assertEqual(saved["message"], original["message"])
            self.assertEqual(saved["captured_utc"] == original["captured_utc"], day == 1)
