"""Resumed principals, real private SQLite and retained workers; no sockets or secrets."""

import asyncio
import json
import unittest
from dataclasses import replace
from functools import partial
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.shared_settings import SharedSettings, SharedSettingsError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_client_connection import GatewayClientConnection
from custom_components.vestahome.gateway_client_host import _dispatch
from custom_components.vestahome.gateway_ledger import _document
from custom_components.vestahome.gateway_sessions import GatewaySessions
from custom_components.vestahome.gateway_shared_settings import (
    BoardBindings,
    SharedSettingsGateway,
    request,
)
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests import test_gateway_guarded_ledger as guarded
from tests import test_gateway_sessions as session_fixture
from tests.test_shared_settings import BOARD, BOARDS, ZONES, next_state, profile_state


class SettingsExchangeTests(unittest.IsolatedAsyncioTestCase):
    scopes = ("board-profile", "content")
    loop_factory = guarded.PollingWorkerLoop
    make_store = guarded.GuardedLedgerTests.make_store
    make_host = guarded.GuardedLedgerTests.make_host
    commit = guarded.GuardedLedgerTests.commit
    payload = session_fixture.SessionTests.payload
    resume = session_fixture.SessionTests.resume

    def capture(self):
        return self.reviews.capture(
            self.principal,
            self.request,
            scopes=frozenset(self.scopes),
            boards=frozenset({"board-a"}),
            ledger=self.before_state(),
        )

    def before_state(self):
        from tests.test_gateway_identity import empty

        return empty(self.identity)

    async def seed_settings(self):
        await guarded.GuardedLedgerTests.asyncSetUp(self)
        self.request = replace(
            self.request, request=replace(self.request.request, scopes=self.scopes)
        )
        self.sessions = GatewaySessions(self.host)
        self.host.retire_grants = self.sessions.retire
        await self.commit()
        await self.coordinator.activate()
        self.client = GatewayClientConnection(self.sessions, self.principal)
        self.resume_request = _document(
            replace(self.request.request, operation="resume", epoch="1", revision="1")
        )
        await self.resume()
        self.library = LibraryHost(
            InstallationRepository(self.root / "content/library.sqlite3"),
            self.execute,
        )
        self.addAsyncCleanup(self.library.async_stop, None)
        await self.library.async_start()
        await self.library.async_attach_existing_connected(lambda: None)
        self.roles = self.library.connected_library.authority.store
        group = str(uuid4())

        def enroll(value):
            value["groups"][group] = "Admin"
            value["computers"][self.request.client] = dict(
                user=self.principal.user_id,
                token=self.principal.token_id,
                approved=True,
                group=group,
            )

        await self.execute(partial(self.roles.change, 1, enroll, lambda: None))
        document = profile_state(collection=self.library.service._startup_collection).document()
        document.update(coordinator=self.identity.coordinator, history=self.identity.history)
        self.before = SharedSettings(self.payload(document))
        store = SharedSettingsStore(self.root / "shared-settings", self.before.context)
        await self.execute(partial(store.initialize, self.before, BOARDS, ZONES))
        self.settings_current = True
        return store

    async def asyncSetUp(self):
        store = await self.seed_settings()
        self.participant = SharedSettingsHost(store, self.execute)
        self.binding = BoardBindings({BOARD: "board-a"}, BOARDS)
        self.gateway = SharedSettingsGateway(self.participant, lambda: self.binding, ZONES)
        self.library.shared_settings = self.gateway

    async def asyncTearDown(self):
        self.release.set()
        await self.participant.stop()
        await session_fixture.SessionTests.asyncTearDown(self)

    def wire(self, command="read", operation=None, before=None, after=None):
        return dict(
            version=1,
            kind="shared-settings-request",
            request=str(uuid4()),
            coordinator=self.before.context[0],
            history=self.before.context[1],
            collection=self.before.context[2],
            command=command,
            operation=operation,
            expected=None if before is None else before.export().decode(),
            proposed=None if after is None else after.export().decode(),
        )

    def check(self):
        if not self.settings_current:
            raise SharedSettingsError("shared_settings_offline")

    async def exchange(self, value):
        return json.loads(
            await _dispatch(None, self.client, self.payload(value), self.library, self.check)
        )

    async def test_read_update_lost_reply_lookup_and_restart_preserve_profiles(self):
        result = await self.exchange(self.wire())
        self.assertEqual(SharedSettings(result["snapshot"].encode()), self.before)
        after = next_state(self.before)
        operation = str(uuid4())
        update = self.wire("update", operation, self.before, after)
        self.assertIsNotNone(request(self.payload(update)))
        committed = await self.exchange(update)
        self.assertEqual(SharedSettings(committed["snapshot"].encode()), after)
        later = next_state(after)
        await self.exchange(self.wire("update", str(uuid4()), after, later))
        original = await self.exchange(self.wire("lookup", operation))
        self.assertEqual(SharedSettings(original["snapshot"].encode()), after)
        self.assertEqual((await self.participant.read(self.check)), later)
        self.assertIsNone((await self.exchange(self.wire("lookup", str(uuid4()))))["snapshot"])
        await self.exchange(update)
        self.assertEqual((await self.participant.read(self.check)), later)
        store = SharedSettingsStore(self.participant.store.directory, self.before.context)
        self.assertEqual(await self.execute(store.read), later)

    async def test_missing_board_permission_and_binding_never_deliver_profile(self):
        self.binding = BoardBindings({BOARD: "board-other"}, BOARDS)
        with self.assertRaises(GatewayAuthorizationError):
            await self.exchange(self.wire())
        self.binding = BoardBindings({}, frozenset())
        with self.assertRaises(SharedSettingsError):
            await self.exchange(self.wire())

    async def test_revoked_role_cannot_receive_original_held_on_worker(self):
        operation = str(uuid4())
        updated = next_state(self.before)
        await self.exchange(self.wire("update", operation, self.before, updated))
        lookup = self.participant.store.lookup

        def revoke_after_lookup(*args):
            result = lookup(*args)
            self.roles.change(
                2,
                lambda policy: policy["computers"][self.request.client].update(approved=False),
                lambda: None,
            )
            return result

        with (
            patch.object(self.participant.store, "lookup", revoke_after_lookup),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await self.exchange(self.wire("lookup", operation))
        self.assertEqual(await self.execute(self.participant.store.read), updated)
        self.assertEqual(
            await self.execute(partial(lookup, operation, self.request.client)), updated
        )

    async def test_late_binding_replacement_suppresses_delivery_without_guessing_mapping(self):
        original = self.participant.store.read

        def changed():
            result = original()
            self.binding = BoardBindings({BOARD: "board-a"}, BOARDS)
            return result

        with (
            patch.object(self.participant.store, "read", changed),
            self.assertRaises(SharedSettingsError),
        ):
            await self.exchange(self.wire())

    async def test_missing_required_role_owner_refuses_shared_settings(self):
        with (
            patch.object(self.library, "connected_library", None),
            patch.object(self.participant, "read") as read,
            self.assertRaises(ApprovalError),
        ):
            await self.exchange(self.wire())
        read.assert_not_called()

    async def test_revocation_at_commit_leaves_no_receipt(self):
        operation = str(uuid4())
        original = self.participant.store.update

        def revoked(*args):
            self.settings_current = False
            return original(*args)

        with (
            patch.object(self.participant.store, "update", revoked),
            self.assertRaises(SharedSettingsError),
        ):
            await self.exchange(
                self.wire("update", operation, self.before, next_state(self.before))
            )
        self.settings_current = True
        self.assertEqual(await self.execute(self.participant.store.read), self.before)
        self.assertIsNone(
            await self.execute(partial(self.participant.store.lookup, operation, "client-a"))
        )

    async def test_strict_wire_rejects_duplicates_secrets_foreign_context_and_wrong_shapes(self):
        valid = self.wire()
        for value in (
            valid | {"version": True},
            valid | {"version": 1.0},
            valid | {"extra": 1},
            valid | {"command": "publish"},
            valid | {"operation": str(uuid4())},
            valid | {"expected": "secret"},
            valid | {"request": "bad"},
            valid | {"command": "lookup"},
            valid | {"kind": "other"},
        ):
            with self.subTest(value=value):
                self.assertIsNone(request(self.payload(value)))
        self.assertIsNone(request(b'{"version":1,"version":1}'))
        update = self.wire("update", str(uuid4()), self.before, next_state(self.before))
        for value in (
            update | {"collection": str(uuid4())},
            update | {"proposed": "{}"},
            update | {"expected": None},
        ):
            self.assertIsNone(request(self.payload(value)))
        self.assertIsNone(request(b"[" * 10000))
        self.assertIsNone(request(b"x" * (256 * 1024 + 1)))

    async def test_cancelled_update_retires_commit_and_retains_worker_until_drained(self):
        self.worker_release.clear()
        original = self.participant.store.update

        def blocked(*args):
            self.worker_entered.set()
            if not self.worker_release.wait(5):
                raise AssertionError("Synthetic worker was not released")
            return original(*args)

        operation = str(uuid4())
        with patch.object(self.participant.store, "update", blocked):
            task = asyncio.create_task(
                self.exchange(self.wire("update", operation, self.before, next_state(self.before)))
            )
            try:
                async with asyncio.timeout(5):
                    while not self.worker_entered.is_set():
                        await asyncio.sleep(0.001)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertFalse(self.participant._pending.done())
                self.participant.begin_close()
            finally:
                self.worker_release.set()
                await self.participant.stop()
        self.assertEqual(await self.execute(self.participant.store.read), self.before)
        self.assertIsNone(
            await self.execute(partial(self.participant.store.lookup, operation, "client-a"))
        )
