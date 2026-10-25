"""Actual private SQL/retained-worker reads, synthetic identity, no network or HA."""

import asyncio
import hashlib
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.gateway_authorization import (
    GatewayAuthorizationError,
    PairingAuthority,
)
from custom_components.vestahome.gateway_identity import CoordinatorIdentity
from custom_components.vestahome.gateway_library_portable import PortableReadRequest
from custom_components.vestahome.gateway_library_read import LibraryReadError, LibraryReadSession
from custom_components.vestahome.gateway_library_reader import LibraryReadRequest, read_snapshot
from custom_components.vestahome.gateway_library_response import validate_response
from custom_components.vestahome.gateway_principal import HaPrincipal
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_pages import PageCursor
from custom_components.vestahome.library_service import LibraryService
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_gateway_approvals import ORIGIN
from tests.test_gateway_authorization import FakeAuth, FakeBus
from tests.test_gateway_library_read import FakeCoordinator

CANDLE = "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"


class GatewayLibraryReaderTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-gateway-read-test-")
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "private" / "library.sqlite3"
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.calls = 0
        self.repository = InstallationRepository(self.path)
        self.service = LibraryService(self.repository, self.execute)
        self.addAsyncCleanup(self.service.async_close)
        self.identity = CoordinatorIdentity(ORIGIN, "coordinator-a", "history-a")

    async def execute(self, call):
        self.calls += 1
        future = self.pool.submit(call)
        async with asyncio.timeout(8):
            while not future.done():
                await asyncio.sleep(0.001)
        return future.result()

    async def mutate(self, command, *arguments):
        def change():
            repository = self.repository.repository
            token = repository.prepare(command, *arguments)
            return repository.execute(token, command, *arguments)

        return await self.execute(change)

    async def read(self, request, expected=None):
        return await self.service.async_gateway_read(self.identity, request, expected)

    async def authorized_session(self):
        owner = object()
        user = SimpleNamespace(id="user-a", is_active=True, is_admin=True, refresh_tokens={})
        token = SimpleNamespace(
            id="token-a",
            user=user,
            token_type="long_lived_access_token",
            created_at=datetime.fromtimestamp(900, UTC),
            access_token_expiration=timedelta(seconds=200),
            expire_at=None,
        )
        user.refresh_tokens[token.id] = token
        hass = SimpleNamespace(auth=FakeAuth(user, token), bus=FakeBus())
        connection = SimpleNamespace(
            hass=hass, user=user, refresh_token_id=token.id, subscriptions={}
        )
        principal = await HaPrincipal.bind(
            hass,
            connection,
            owner,
            lambda value: value is owner,
            listen=hass.bus.async_listen,
            now=lambda: 1000,
        )
        pairings, coordinator = PairingAuthority(owner), FakeCoordinator(owner)
        coordinator.identity = self.identity

        async def cleanup():
            principal.close()
            pairings.close()
            self.assertEqual(connection.subscriptions, {})
            self.assertEqual(hass.auth.callbacks, set())
            self.assertEqual(hass.bus.listeners, [])

        self.addAsyncCleanup(cleanup)
        pairings.approve(principal, "client-a", frozenset({"content"}), frozenset())
        return (
            LibraryReadSession(principal, pairings, coordinator, owner, "client-a"),
            pairings,
            coordinator,
        )

    async def test_not_started_invalid_inputs_and_mutation_kinds_do_not_launch_work(self):
        with self.assertRaisesRegex(LibraryStorageError, "library_not_ready"):
            await self.read(LibraryReadRequest("categories"))
        self.assertFalse(self.path.exists())
        await self.service.async_start()
        calls = self.calls
        for kind in ("delete", "create", "publish", "history", "templates", "credential", []):
            with self.assertRaises(LibraryError):
                LibraryReadRequest(kind)
        for request in ({"kind": "categories"}, None):
            with self.assertRaises(LibraryError):
                await self.read(request)
        with self.assertRaises(LibraryError):
            await self.service.async_gateway_read(object(), LibraryReadRequest("categories"))
        self.assertEqual(self.calls, calls)

    async def test_portable_pages_use_real_authorized_sql_and_independent_validation(self):
        await self.service.async_start()
        session, _, _ = await self.authorized_session()

        async def close_session():
            session.close()

        self.addAsyncCleanup(close_session)

        def binding():
            return self.repository.repository._transaction(
                lambda catalog: catalog.connection.execute(
                    "SELECT catalog_id,revision,manifest_sha256 FROM catalog_state"
                ).fetchone()
            )

        installed = await self.execute(binding)
        catalog = {"id": installed[0], "revision": str(installed[1]), "sha256": installed[2].hex()}
        stamp = None
        for kind in ("categories", "boards"):
            after, count = None, 0
            while True:
                request = PortableReadRequest(
                    "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", kind, after, 2
                )
                delivered = []
                await session.read_portable(self.service, request, delivered.append)
                self.assertEqual(len(delivered), 1)
                page = delivered[0]
                stamp = stamp or page.stamp
                self.assertEqual(page.stamp, stamp)
                self.assertTrue(
                    validate_response(page.payload, request.request, kind, catalog, stamp, after)
                )
                payload = json.loads(page.payload)
                count += len(payload["entries"])
                after = payload["next"]
                if after is None:
                    break
            self.assertGreater(count, 0)

    async def test_request_bounds_scope_and_inactive_history_fail_before_worker_launch(self):
        await self.service.async_start()
        calls = self.calls
        for arguments in (
            {"kind": "boards", "limit": True},
            {"kind": "boards", "limit": 65},
            {"kind": "categories", "trashed": True},
            {"kind": "board"},
            {"kind": "original", "identity": CANDLE, "limit": 1},
            {"kind": "categories", "cursor": {}},
        ):
            with self.assertRaises(LibraryError):
                LibraryReadRequest(**arguments)
        page = await self.read(LibraryReadRequest("categories"))
        calls += 1
        with self.assertRaises(LibraryError):
            await self.read(
                LibraryReadRequest("boards"), replace(page.stamp, history="wrong-history")
            )
        cursor = PageCursor(page.stamp.collection, 0, ("catalog-items", None, 0), 1, CANDLE)
        with self.assertRaises(LibraryError):
            LibraryReadRequest("boards", cursor=cursor)
        self.assertEqual(self.calls, calls)

    async def test_legacy_repository_is_not_migrated_or_read_as_a_catalog(self):
        from custom_components.vestahome.library_database import LibraryDatabase
        from custom_components.vestahome.library_repository import SqliteLibrary

        legacy_path = self.path.parent.parent / "legacy.sqlite3"
        await self.execute(lambda: LibraryDatabase(legacy_path).create())
        legacy = SqliteLibrary(legacy_path)
        await self.execute(legacy.validate_startup)
        before = legacy_path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "unsupported_library_read"):
            await self.execute(
                lambda: read_snapshot(legacy, self.identity, LibraryReadRequest("categories"), None)
            )
        self.assertEqual(legacy_path.read_bytes(), before)

    async def test_categories_boards_payloads_and_catalog_share_one_snapshot_without_writes(self):
        await self.service.async_start()
        before = hashlib.sha256(self.path.read_bytes()).digest()
        page = await self.read(LibraryReadRequest("categories", limit=64))
        payload = json.loads(page.payload)
        self.assertEqual(set(payload), {"kind", "catalog", "data"})
        self.assertEqual(payload["data"]["generation"], str(page.stamp.generation))
        self.assertEqual(len(payload["catalog"]["sha256"]), 64)
        boards = await self.read(LibraryReadRequest("boards", limit=64), page.stamp)
        self.assertEqual(boards.stamp, page.stamp)
        self.assertTrue(json.loads(boards.payload)["data"]["entries"])
        original = await self.read(LibraryReadRequest("original", identity=CANDLE), page.stamp)
        detail = json.loads(original.payload)["data"]
        self.assertTrue(detail["is_original"])
        self.assertEqual(detail["name"], "Candle")
        LogicalMessage.from_json(json.dumps(detail["message"]))
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).digest(), before)

    async def test_point_fetch_and_continuation_reject_changed_collection_or_generation(self):
        await self.service.async_start()
        page = await self.read(LibraryReadRequest("categories", limit=1))
        data = json.loads(page.payload)["data"]["next_cursor"]
        cursor = PageCursor(
            data["collection_id"],
            int(data["generation"]),
            tuple(data["scope"]),
            int(data["position"]),
            data["identity"],
        )
        next_page = await self.read(
            LibraryReadRequest("categories", limit=1, cursor=cursor), page.stamp
        )
        self.assertEqual(next_page.stamp, page.stamp)
        with self.assertRaises(LibraryError):
            await self.read(LibraryReadRequest("categories", cursor=cursor))
        await self.mutate("add_category", "Concurrent category")
        for request in (
            LibraryReadRequest("categories", cursor=cursor),
            LibraryReadRequest("original", identity=CANDLE),
        ):
            with self.assertRaisesRegex(LibraryError, "stale_library_snapshot"):
                await self.read(request, page.stamp)
        changed = replace(page.stamp, collection="22222222-2222-4222-8222-222222222222")
        with self.assertRaisesRegex(LibraryError, "stale_library_snapshot"):
            await self.read(LibraryReadRequest("boards"), changed)
        self.assertEqual(self.service.state, "ready")

    async def test_saved_and_deleted_payloads_are_logical_and_generation_fenced(self):
        await self.service.async_start()
        review = await self.execute(lambda: self.repository.repository.review_original(CANDLE))
        result = await self.mutate("replace_original", review, LogicalMessage.blank())
        user = result.references[0][0]
        page = await self.read(LibraryReadRequest("boards", trashed=True))
        deleted = json.loads(page.payload)["data"]["entries"]
        self.assertIn(CANDLE, [entry["id"] for entry in deleted])
        saved = await self.read(LibraryReadRequest("board", identity=user), page.stamp)
        detail = json.loads(saved.payload)["data"]
        self.assertFalse(detail["trashed"])
        self.assertEqual(detail["name"], "Candle")
        self.assertEqual(
            LogicalMessage.from_json(json.dumps(detail["message"])), LogicalMessage.blank()
        )

    async def test_read_is_one_readonly_transaction_and_cannot_run_on_event_loop(self):
        await self.service.async_start()
        repository = await self.execute(lambda: self.repository.repository)
        with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
            read_snapshot(repository, self.identity, LibraryReadRequest("categories"), None)
        with patch.object(
            repository.database, "_connect", wraps=repository.database._connect
        ) as connect:
            await self.read(LibraryReadRequest("categories"))
        self.assertEqual(connect.call_count, 1)
        self.assertEqual(connect.call_args.kwargs, {"readonly": True})

    async def test_caller_cancel_retains_worker_and_shutdown_drains_it(self):
        from custom_components.vestahome import gateway_library_reader

        await self.service.async_start()
        entered, release = threading.Event(), threading.Event()
        original = gateway_library_reader._read

        def blocked(*args):
            entered.set()
            if not release.wait(6):
                raise RuntimeError("synthetic worker barrier")
            return original(*args)

        with patch.object(gateway_library_reader, "_read", side_effect=blocked):
            task = asyncio.create_task(self.read(LibraryReadRequest("categories")))
            try:
                async with asyncio.timeout(3):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                    await self.read(LibraryReadRequest("boards"))
                close = asyncio.create_task(self.service.async_close())
                await asyncio.sleep(0)
                self.assertFalse(close.done())
                release.set()
                await close
            finally:
                release.set()
                await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(self.service.state, "closed")

    async def test_session_bridge_passes_only_its_retained_identity_and_expected_stamp(self):
        await self.service.async_start()
        delivered = []
        session, pairings, _coordinator = await self.authorized_session()
        await session.read_library(self.service, LibraryReadRequest("categories"), delivered.append)
        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0].stamp.coordinator, self.identity.coordinator)
        pairings.unpair("client-a")
        calls = self.calls
        with self.assertRaises(GatewayAuthorizationError):
            await session.read_library(self.service, LibraryReadRequest("boards"), delivered.append)
        self.assertEqual(self.calls, calls)
        with self.assertRaises(LibraryReadError):
            # A page cannot exceed the existing worker-to-loop byte bound.
            from custom_components.vestahome.gateway_library_read import SnapshotReadPage

            SnapshotReadPage(delivered[0].stamp, b"x" * (256 * 1024 + 1))

    async def test_identity_change_during_actual_worker_read_suppresses_private_delivery(self):
        from custom_components.vestahome import gateway_library_reader

        await self.service.async_start()
        session, _pairings, coordinator = await self.authorized_session()
        delivered = []
        entered, release = threading.Event(), threading.Event()
        original = gateway_library_reader._read

        def blocked(*args):
            entered.set()
            if not release.wait(6):
                raise RuntimeError("synthetic worker barrier")
            return original(*args)

        with patch.object(gateway_library_reader, "_read", side_effect=blocked):
            task = asyncio.create_task(
                session.read_library(
                    self.service, LibraryReadRequest("categories"), delivered.append
                )
            )
            try:
                async with asyncio.timeout(3):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                coordinator.generation += 1
                release.set()
                with self.assertRaises(LibraryReadError):
                    await task
            finally:
                release.set()
                await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(delivered, [])
