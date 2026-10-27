"""Actual runtime enablement over isolated SQLite and fresh fake HA identities."""

import asyncio
import json
import sqlite3
import threading
import unittest
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import library_adoption_snapshot
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.library_adoption_control import (
    COMMAND,
    async_control,
    retire_adoption,
)
from custom_components.vestahome.library_adoption_receipts import FILENAME, AdoptionReceiptStore
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from tests import test_gateway_client_host as fixture
from tests.test_adoption_negotiation import offer
from tests.test_gateway_library_adoption_wire import request as adoption_request


class AdoptionControlTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = fixture.ClientTransportTests.loop_factory
    make_store = fixture.ClientTransportTests.make_store
    make_host = fixture.ClientTransportTests.make_host
    capture = fixture.ClientTransportTests.capture
    commit = fixture.ClientTransportTests.commit
    bind = fixture.ClientTransportTests.bind
    client_bind = fixture.ClientTransportTests.client_bind
    send = fixture.ClientTransportTests.send
    prepare_resume = fixture.ClientTransportTests.prepare_resume
    attach_library = fixture.ClientTransportTests.attach_library
    library_request = fixture.ClientTransportTests.library_request
    asyncSetUp = fixture.ClientTransportTests.asyncSetUp
    asyncTearDown = fixture.ClientTransportTests.asyncTearDown

    async def control(self, action="status", *, connection=None, **extra):
        message = {"id": 1, "type": COMMAND, "action": action}
        if action != "status":
            message["confirmed"] = True
        message.update(extra)
        await async_control(self.hass, connection or self.browser, message, bind=self.bind)
        return self.responses[-1]

    async def ready(self, *, initialize=True):
        library = await self.attach_library()
        store = AdoptionReceiptStore(self.root / "library" / FILENAME)
        if initialize:

            def create():
                repository = library.service._repository.repository
                collection = repository._transaction(
                    lambda catalog: catalog.connection.execute(
                        "SELECT collection_id FROM collection"
                    ).fetchone()[0]
                )
                store.initialize(collection)

            await library.service._call(create)
        return library, store

    async def test_default_and_status_never_create_receipts_or_enable_gateway(self):
        library, store = await self.ready(initialize=False)
        self.assertEqual((await self.control())[1], {"enabled": False, "changing": False})
        self.assertIsNone(library.adoption_receipts)
        self.assertFalse(store.path.exists())
        self.assertFalse(store.marker.exists())
        self.assertEqual(library.service.state, "ready")

    async def test_missing_participant_is_not_initialized_or_allowed_to_poison_library(self):
        library, store = await self.ready(initialize=False)
        self.assertEqual((await self.control("enable"))[1], "unavailable")
        self.assertIsNone(library.adoption_receipts)
        self.assertFalse(store.path.exists())
        self.assertFalse(store.marker.exists())
        self.assertEqual(library.service.state, "ready")
        self.assertIsNotNone(library.service._adoption_receipts)

    async def test_enable_disable_and_restart_preserve_receipts_and_backup_expectation(self):
        library, store = await self.ready()
        before = store.path.read_bytes(), store.marker.read_bytes()
        self.assertTrue((await self.control("enable"))[1]["enabled"])
        first = library.adoption_receipts
        self.assertIs(library.service._adoption_receipts, first)
        self.assertFalse((await self.control("disable"))[1]["enabled"])
        self.assertIs(library.service._adoption_receipts, first)
        self.assertEqual(before, (store.path.read_bytes(), store.marker.read_bytes()))
        self.assertTrue((await self.control("enable"))[1]["enabled"])
        self.assertIsNot(library.adoption_receipts, first)
        replacement = LibraryHost(library.service._repository, self.execute)
        self.assertFalse(replacement.adoption.status()["enabled"])
        await replacement.async_stop(None)
        self.assertEqual(before, (store.path.read_bytes(), store.marker.read_bytes()))

    async def test_dedicated_inactive_demoted_or_revoked_browser_cannot_enable(self):
        library, _ = await self.ready()
        self.assertEqual(
            (await self.control("enable", connection=self.connection))[1], "unavailable"
        )
        self.user.is_admin = False
        self.assertEqual((await self.control("enable"))[1], "unavailable")
        self.user.is_admin = True
        self.user.is_active = False
        self.assertEqual((await self.control("enable"))[1], "unavailable")
        self.user.is_active = True
        self.auth.revoke_token(self.browser_token.id)
        self.assertEqual((await self.control("enable"))[1], "unavailable")
        self.assertIsNone(library.adoption_receipts)

    async def test_exact_outer_fields_and_boolean_confirmation_required(self):
        library, _ = await self.ready()
        for extra in ({"confirmed": False}, {"confirmed": 1}, {"path": "private"}, {"payload": {}}):
            self.assertEqual((await self.control("enable", **extra))[1], "invalid_format")
        self.assertIsNone(library.adoption_receipts)

    async def test_enablement_requires_new_connection_negotiation_after_disable(self):
        library, _ = await self.ready()
        await self.send(await self.prepare_resume())
        self.assertEqual(json.loads((await self.send(offer()))[1])["status"], "unsupported")
        await self.control("enable")
        self.assertEqual(json.loads((await self.send(offer()))[1])["status"], "supported")
        client = next(iter(self.manager.clients)).client
        original = client._adoption
        await self.control("disable")
        self.assertIsNone(library.adoption_receipts)
        await self.control("enable")
        self.assertNotEqual(original, (library.service, library.adoption_receipts))
        await self.send(offer())
        self.assertEqual(client._adoption, (library.service, library.adoption_receipts))

    async def test_disable_retires_only_adoption_commit_fences(self):
        library, _ = await self.ready()
        retired = []
        adoption = SimpleNamespace(retire=lambda: retired.append("adoption"))
        ordinary = SimpleNamespace(retire=lambda: retired.append("ordinary"))

        # Identity-hashable objects model only the memory retirement notification.
        class Fence:
            def __init__(self, callback):
                self.retire = callback

        remove_adoption = library.service.watch_adoption_commit(Fence(adoption.retire))
        remove_ordinary = library.service.watch_gateway_commit(Fence(ordinary.retire))
        try:
            await self.control("disable")
            self.assertEqual(retired, ["adoption"])
        finally:
            remove_adoption()
            remove_ordinary()

    async def test_reload_and_retry_retire_enablement_without_closing_process_library(self):
        library, store = await self.ready()
        before = store.path.read_bytes(), store.marker.read_bytes()
        await self.control("enable")
        retire_adoption(self.hass)
        self.assertIs(self.hass.data[DATA_KEY], library)
        self.assertIsNone(library.adoption_receipts)
        self.assertEqual(library.service.state, "ready")
        await self.control("enable")
        await library.async_start()
        self.assertIsNone(library.adoption_receipts)
        self.assertEqual(library.service.state, "ready")
        self.assertEqual(before, (store.path.read_bytes(), store.marker.read_bytes()))

    async def test_foreign_future_corrupt_and_partial_receipts_fail_without_repair(self):
        library, store = await self.ready()
        original = store.path.read_bytes(), store.marker.read_bytes()

        def change(sql):
            with closing(sqlite3.connect(store.path, autocommit=True)) as connection:
                connection.execute(sql)

        for fault in ("future", "foreign", "corrupt", "missing-db", "missing-marker"):
            with self.subTest(fault=fault):
                store.path.write_bytes(original[0])
                store.marker.write_bytes(original[1])
                if fault == "future":
                    await self.execute(lambda: change("PRAGMA user_version=99"))
                elif fault == "foreign":
                    await self.execute(
                        lambda: change(
                            "UPDATE state SET collection='11111111-1111-4111-8111-111111111111'"
                        )
                    )
                elif fault == "corrupt":
                    store.marker.write_bytes(b"invalid")
                elif fault == "missing-db":
                    store.path.unlink()
                else:
                    store.marker.unlink()
                before = (
                    store.path.read_bytes() if store.path.exists() else None,
                    store.marker.read_bytes() if store.marker.exists() else None,
                )
                self.assertEqual((await self.control("enable"))[1], "unavailable")
                self.assertIsNone(library.adoption_receipts)
                self.assertEqual(library.service.state, "ready")
                self.assertEqual(
                    before,
                    (
                        store.path.read_bytes() if store.path.exists() else None,
                        store.marker.read_bytes() if store.marker.exists() else None,
                    ),
                )

    async def test_cancel_revoke_disable_replace_and_stop_cannot_revive_late_enablement(self):
        library, _ = await self.ready()
        entered, release = threading.Event(), threading.Event()
        original = library_adoption_snapshot.snapshot

        def held(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("Fixture barrier timed out.")
            return original(*args, **kwargs)

        with patch.object(library_adoption_snapshot, "snapshot", held):
            for action in ("cancel", "disable", "revoke", "replace", "stop"):
                with self.subTest(action=action):
                    entered.clear()
                    release.clear()
                    running = asyncio.create_task(self.control("enable"))
                    try:
                        async with asyncio.timeout(5):
                            while not entered.is_set():
                                await asyncio.sleep(0.001)
                        if action == "cancel":
                            running.cancel()
                        elif action == "disable":
                            await self.control("disable")
                        elif action == "revoke":
                            self.user.is_admin = False
                        elif action == "replace":
                            self.hass.data[DATA_KEY] = object()
                        else:
                            stopping = asyncio.create_task(library.async_stop(None))
                            await asyncio.sleep(0)
                            self.assertFalse(stopping.done())
                            stopping.cancel()
                            with self.assertRaises(asyncio.CancelledError):
                                await stopping
                            self.assertFalse(library._stop_task.cancelled())
                        self.assertIsNone(library.adoption_receipts)
                    finally:
                        release.set()
                    if action == "cancel":
                        with self.assertRaises(asyncio.CancelledError):
                            await running
                    else:
                        await running
                    await library.adoption.drain()
                    self.assertIsNone(library.adoption_receipts)
                    self.assertFalse(library.adoption.status()["changing"])
                    self.user.is_admin = True
                    self.hass.data[DATA_KEY] = library
                    if action == "stop":
                        await library._stop_task
                        self.assertEqual(library.service.state, "closed")

    async def prepared(self):
        library, store = await self.ready()
        await self.control("enable")
        self.resume_frame = await self.prepare_resume()
        await self.send(self.resume_frame)
        await self.send(offer())
        page = json.loads((await self.send(self.library_request()))[1])
        value = adoption_request()
        category, board = str(uuid4()), str(uuid4())
        value["proposal"].update(
            stamp=page["stamp"],
            catalog=page["catalog"],
            categories=[{"source": "0", "id": category, "name": "New category"}],
        )
        value["proposal"]["boards"][0].update(id=board, category=category, category_revision=None)
        prepared = json.loads((await self.send(value))[1])
        self.assertEqual(prepared["status"], "prepared")
        value.update(phase="execute", token=prepared["token"], request=str(uuid4()))
        return library, store, value, board

    async def test_enabled_host_commits_and_recovers_original_after_explicit_reenable(self):
        library, _, value, board = await self.prepared()
        result = json.loads((await self.send(value))[1])
        self.assertEqual(result["status"], "committed")
        await self.control("disable")
        await self.control("enable")
        await self.send(offer())
        value.update(phase="reconcile", request=str(uuid4()))
        recovered = json.loads((await self.send(value))[1])
        self.assertEqual(recovered["result"], result["result"])
        self.assertEqual((await library.service.async_get(board)).revision, 1)

    async def test_disable_before_claim_rolls_back_execution_and_retains_pending_original(self):
        library, store, value, board = await self.prepared()
        entered, release = threading.Event(), threading.Event()
        original = CommitFence.claim

        def held(fence):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("Fixture barrier timed out.")
            return original(fence)

        with patch.object(CommitFence, "claim", held):
            execution = asyncio.create_task(self.send(value))
            try:
                async with asyncio.timeout(5):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                await self.control("disable")
                self.assertIsNone(library.adoption_receipts)
            finally:
                release.set()
            self.assertEqual((await execution)[1], "unconfirmed")
        self.assertEqual(library.service.state, "ready")
        with self.assertRaises(LibraryError):
            await library.service.async_get(board)
        _, originals = await library.service._call(
            lambda: library_adoption_snapshot.snapshot(library.service._repository, store)
        )
        self.assertEqual(len(originals), 1)
        self.assertIsNone(originals[0][-1])

    async def test_disable_after_commit_suppresses_delivery_but_preserves_original_lookup(self):
        library, _, value, board = await self.prepared()
        entered, release = threading.Event(), threading.Event()
        catalog = await library.service._call(lambda: library.service._repository.repository)

        def held():
            entered.set()
            if not release.wait(5):
                raise RuntimeError("Fixture barrier timed out.")

        with patch.object(catalog, "_after_commit", held):
            execution = asyncio.create_task(self.send(value))
            try:
                async with asyncio.timeout(5):
                    while not entered.is_set():
                        await asyncio.sleep(0.001)
                await self.control("disable")
            finally:
                release.set()
            self.assertEqual((await execution)[1], "unconfirmed")
        self.assertEqual((await library.service.async_get(board)).revision, 1)
        await self.control("enable")
        await self.send(self.resume_frame)
        await self.send(offer())
        value.update(phase="reconcile", request=str(uuid4()))
        recovered = json.loads((await self.send(value))[1])
        self.assertEqual(recovered["status"], "committed")
        self.assertEqual(recovered["result"]["boards"], [{"id": board, "revision": "1"}])
        self.assertEqual((await library.service.async_get(board)).revision, 1)
