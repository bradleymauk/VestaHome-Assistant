"""Real principal/pairing admission with synthetic identity and reader seams."""

import asyncio
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_authorization import (
    GatewayAuthorizationError,
    PairingAuthority,
)
from custom_components.vestahome.gateway_library_read import (
    MAX_PAGE_BYTES,
    LibraryReadError,
    LibraryReadSession,
    SnapshotReadPage,
)
from custom_components.vestahome.gateway_principal import HaPrincipal
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_authorization import FakeAuth, FakeBus
from tests.test_gateway_snapshot_stamp import STAMP


class FakeCoordinator:
    """Identity seam only; actual CoordinatorOwner lease has its own disk tests."""

    def __init__(self, owner):
        self.owner, self.generation, self.active = owner, 1, True
        self.identity = SimpleNamespace(coordinator=STAMP.coordinator, history=STAMP.history)

    def capture_read(self, owner):
        if owner is not self.owner or not self.active:
            raise ApprovalError()
        generation = self.generation

        def check():
            if not self.active or self.generation != generation:
                raise ApprovalError()

        return SimpleNamespace(identity=self.identity, check=check)


class LibraryReadTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.owner = object()
        self.current = self.owner
        self.user = SimpleNamespace(id="user-a", is_active=True, is_admin=True, refresh_tokens={})
        self.token = SimpleNamespace(
            id="token-a",
            user=self.user,
            token_type="long_lived_access_token",
            created_at=datetime.fromtimestamp(900, UTC),
            access_token_expiration=timedelta(seconds=200),
            expire_at=None,
        )
        self.user.refresh_tokens[self.token.id] = self.token
        self.auth = FakeAuth(self.user, self.token)
        self.hass = SimpleNamespace(auth=self.auth, bus=FakeBus())
        self.connection = SimpleNamespace(
            hass=self.hass, user=self.user, refresh_token_id=self.token.id, subscriptions={}
        )
        self.principal = await HaPrincipal.bind(
            self.hass,
            self.connection,
            self.owner,
            lambda owner: owner is self.current,
            listen=self.hass.bus.async_listen,
            now=lambda: 1000,
        )
        self.pairings = PairingAuthority(self.owner)
        self.coordinator = FakeCoordinator(self.owner)
        self.delivered, self.seen = [], []
        self.page = SnapshotReadPage(STAMP, b"synthetic opaque page")

    async def asyncTearDown(self):
        self.principal.close()
        self.pairings.close()
        self.assertEqual(self.connection.subscriptions, {})
        self.assertEqual(self.auth.callbacks, set())
        self.assertEqual(self.hass.bus.listeners, [])

    def approve(self, scopes=frozenset({"content"})):
        self.pairings.approve(self.principal, "client-a", scopes, frozenset())

    def session(self, client="client-a"):
        return LibraryReadSession(
            self.principal, self.pairings, self.coordinator, self.owner, client
        )

    async def reader(self, expected):
        self.seen.append(expected)
        return self.page

    async def test_connection_auth_is_not_content_permission_or_identity_activation(self):
        with self.assertRaises(GatewayAuthorizationError):
            self.session()
        self.approve(frozenset({"board-profile"}))
        with self.assertRaises(GatewayAuthorizationError):
            self.session()
        self.pairings.unpair("client-a")
        self.approve()
        self.coordinator.active = False
        with self.assertRaises(ApprovalError):
            self.session()
        self.assertEqual(self.seen, [])

    async def test_client_assertion_cannot_choose_registration(self):
        self.approve()
        with self.assertRaises(GatewayAuthorizationError):
            self.session("client-b")
        self.assertEqual(self.seen, [])

    async def test_first_page_pins_generation_and_same_snapshot_can_continue(self):
        self.approve()
        session = self.session()
        await session.read(self.reader, self.delivered.append)
        await session.read(self.reader, self.delivered.append)
        self.assertEqual(self.seen, [None, STAMP])
        self.assertEqual(self.delivered, [self.page, self.page])
        session.close()
        with self.assertRaises(LibraryReadError):
            await session.read(self.reader, self.delivered.append)
        self.assertEqual(len(self.seen), 2)

    async def test_mixed_collection_generation_or_authority_retires_download(self):
        self.approve()
        for stamp in (
            replace(STAMP, generation=1),
            replace(STAMP, collection="22222222-2222-4222-8222-222222222222"),
            replace(STAMP, coordinator="different-coordinator"),
            replace(STAMP, history="different-history"),
        ):
            with self.subTest(stamp=stamp):
                self.page = SnapshotReadPage(STAMP, b"first")
                session = self.session()
                await session.read(self.reader, self.delivered.append)
                count = len(self.delivered)
                self.page = SnapshotReadPage(stamp, b"different")
                with self.assertRaises(LibraryReadError):
                    await session.read(self.reader, self.delivered.append)
                self.page = SnapshotReadPage(STAMP, b"original")
                with self.assertRaises(LibraryReadError):
                    await session.read(self.reader, self.delivered.append)
                self.assertEqual(len(self.delivered), count)

    async def test_invalid_first_authority_or_page_never_delivers(self):
        self.approve()
        for page in (None, b"raw", SnapshotReadPage(replace(STAMP, history="other"), b"x")):
            self.page = page
            with self.assertRaises(LibraryReadError):
                await self.session().read(self.reader, self.delivered.append)
        self.assertEqual(self.delivered, [])

    async def test_revocation_unpair_owner_replacement_and_reactivation_during_read(self):
        self.approve()
        # Re-capture a new session for each boundary; owner replacement is last
        # because a real principal must never revive after that invalidation.
        for index, retire in enumerate(
            (
                lambda: self.coordinator.__setattr__("generation", self.coordinator.generation + 1),
                lambda: self.coordinator.__setattr__("active", False),
                lambda: self.pairings.unpair("client-a"),
                lambda: self.__setattr__("current", object()),
            )
        ):
            self.coordinator.active, self.current = True, self.owner
            if index == 3:
                self.approve()
            session = self.session()

            async def changed(_expected, retire=retire):
                retire()
                return self.page

            with self.assertRaises((LibraryReadError, GatewayAuthorizationError)):
                await session.read(changed, self.delivered.append)
        self.assertEqual(self.delivered, [])

    async def test_token_revocation_before_delivery(self):
        self.approve()
        session = self.session()

        async def revoked(_expected):
            self.auth.revoke()
            return self.page

        with self.assertRaises(GatewayAuthorizationError):
            await session.read(revoked, self.delivered.append)
        self.assertEqual(self.delivered, [])

    async def test_cancel_and_close_during_pending_read_suppress_delivery(self):
        self.approve()
        for cancel in (False, True):
            session = self.session()
            entered, release = asyncio.Event(), asyncio.Event()

            async def blocked(_expected, entered=entered, release=release):
                entered.set()
                await release.wait()
                return self.page

            task = asyncio.create_task(session.read(blocked, self.delivered.append))
            try:
                await entered.wait()
                if cancel:
                    task.cancel()
                else:
                    session.close()
                release.set()
                with self.assertRaises(asyncio.CancelledError if cancel else LibraryReadError):
                    await task
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(self.delivered, [])

    async def test_concurrent_read_is_rejected_without_duplicate_work(self):
        self.approve()
        session = self.session()
        entered, release = asyncio.Event(), asyncio.Event()

        async def blocked(_expected):
            entered.set()
            await release.wait()
            return self.page

        task = asyncio.create_task(session.read(blocked, self.delivered.append))
        try:
            await entered.wait()
            with self.assertRaises(LibraryReadError):
                await session.read(self.reader, self.delivered.append)
            release.set()
            await task
        finally:
            release.set()
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(self.seen, [])
        self.assertEqual(self.delivered, [self.page])

    async def test_cancel_ignoring_reader_cannot_deliver_a_late_page(self):
        self.approve()
        session = self.session()
        entered = asyncio.Event()

        async def noncooperative(_expected):
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return self.page

        task = asyncio.create_task(session.read(noncooperative, self.delivered.append))
        try:
            await entered.wait()
            task.cancel()
            with self.assertRaises(LibraryReadError):
                await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(self.delivered, [])

    async def test_worker_error_is_private_and_retires_session(self):
        self.approve()
        session = self.session()

        async def failed(_expected):
            raise RuntimeError("private synthetic payload")

        with self.assertRaisesRegex(LibraryReadError, "^library_read_unavailable$"):
            await session.read(failed, self.delivered.append)
        with self.assertRaises(LibraryReadError):
            await session.read(self.reader, self.delivered.append)
        for payload in (bytearray(b"x"), b"", b"x" * (MAX_PAGE_BYTES + 1)):
            with self.assertRaises(LibraryReadError):
                SnapshotReadPage(STAMP, payload)
