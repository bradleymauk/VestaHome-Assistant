"""Synthetic principals and real temporary SQL; no HA, sockets or device access."""

import asyncio
import threading
import unittest
from dataclasses import replace

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_identity import CoordinatorIdentity
from custom_components.vestahome.gateway_library_mutation_session import LibraryMutationSession
from custom_components.vestahome.gateway_library_mutations import LibraryMutationRequest
from custom_components.vestahome.gateway_library_reader import LibraryReadRequest
from custom_components.vestahome.library_database import LibraryStorageError
from tests import test_gateway_library_read as authority_fixture
from tests import test_gateway_library_reader as sql_fixture
from tests.test_gateway_approvals import ORIGIN
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


class MutationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop
    execute = sql_fixture.GatewayLibraryReaderTests.execute
    mutate = sql_fixture.GatewayLibraryReaderTests.mutate

    async def asyncSetUp(self):
        await sql_fixture.GatewayLibraryReaderTests.asyncSetUp(self)
        await authority_fixture.LibraryReadTests.asyncSetUp(self)
        self.identity = CoordinatorIdentity(ORIGIN, "coordinator-a", "history-a")
        self.coordinator.identity = self.identity
        self.fences = set()
        capture = self.coordinator.capture_read

        def capture_with_watch(owner):
            lease = capture(owner)

            def watch(fence):
                lease.check()
                self.fences.add(fence)
                return lambda: self.fences.discard(fence)

            lease.watch_commit = watch
            return lease

        self.coordinator.capture_read = capture_with_watch
        self.addAsyncCleanup(authority_fixture.LibraryReadTests.asyncTearDown, self)
        self.pairings.approve(self.principal, "client-a", frozenset({"content"}), frozenset())
        await self.service.async_start()
        created = await self.mutate(
            "create", "Synthetic original", SAVED_CATEGORY_ID, LogicalMessage.blank()
        )
        self.item_id = created.references[0][0]
        page = await self.service.async_gateway_read(
            self.identity, LibraryReadRequest("categories")
        )
        self.request = LibraryMutationRequest(
            page.stamp, "rename", self.item_id, 1, name="Synthetic renamed"
        )
        self.writer = self.writer_session()

        async def close_writer():
            self.writer.close()

        self.addAsyncCleanup(close_writer)

    def writer_session(self):
        return LibraryMutationSession(
            self.principal, self.pairings, self.coordinator, self.owner, "client-a"
        )

    async def run_phase(self, phase, token=None, request=None, writer=None):
        return await (writer or self.writer).perform(
            self.service, request or self.request, phase, token
        )

    async def test_prepare_is_pending_then_execute_is_idempotent_and_preserves_payload(self):
        before = await self.service.async_get(self.item_id)
        token = await self.run_phase("prepare")
        self.assertIsNone(await self.run_phase("reconcile", token))
        self.assertEqual(await self.service.async_get(self.item_id), before)
        result = await self.run_phase("execute", token)
        self.assertEqual(await self.run_phase("execute", token), result)
        self.assertEqual(await self.run_phase("reconcile", token), result)
        after = await self.service.async_get(self.item_id)
        self.assertEqual(after.name, "Synthetic renamed")
        self.assertEqual(after.revision, 2)
        self.assertEqual(after.message, before.message)
        self.assertEqual(after.captured_utc, before.captured_utc)
        self.assertEqual(result.generation, self.request.stamp.generation + 1)
        self.assertEqual(self.fences, set())
        self.assertEqual(self.pairings._commit_fences, set())

    async def test_receipt_requires_original_arguments_and_actor_epoch_even_for_lookup(self):
        token = await self.run_phase("prepare")
        result = await self.run_phase("execute", token)
        for phase in ("execute", "reconcile"):
            with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                await self.run_phase(phase, token, replace(self.request, name="Different"))
        self.pairings.unpair("client-a")
        self.pairings.approve(self.principal, "client-a", frozenset({"content"}), frozenset())
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            await self.run_phase("reconcile", token, writer=self.writer_session())
        self.assertEqual(result.references, ((self.item_id, 2),))

    async def test_fresh_session_same_durable_registration_can_reconcile_original_outcome(self):
        token = await self.run_phase("prepare")
        result = await self.run_phase("execute", token)
        self.writer.close()
        writer = self.writer_session()
        await self.mutate("rename", self.item_id, 2, "Later edit")
        self.assertEqual(await self.run_phase("reconcile", token, writer=writer), result)
        self.assertEqual((await self.service.async_get(self.item_id)).name, "Later edit")

    async def test_stale_snapshot_and_revision_roll_back_without_poisoning_service(self):
        token = await self.run_phase("prepare")
        await self.mutate("rename", self.item_id, 1, "Concurrent edit")
        with self.assertRaisesRegex(LibraryError, "stale_library_snapshot"):
            await self.run_phase("execute", token)
        self.assertIsNone(await self.run_phase("reconcile", token))
        page = await self.service.async_gateway_read(
            self.identity, LibraryReadRequest("categories")
        )
        stale_revision = replace(self.request, stamp=page.stamp)
        token = await self.run_phase("prepare", request=stale_revision)
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            await self.run_phase("execute", token, stale_revision)
        self.assertEqual(self.service.state, "ready")

    async def test_move_and_atomic_edit_reuse_catalog_rules(self):
        category = (await self.service.async_page_categories()).entries[0]
        for command in ("move", "edit"):
            page = await self.service.async_gateway_read(
                self.identity, LibraryReadRequest("categories")
            )
            item = await self.service.async_get(self.item_id)
            request = LibraryMutationRequest(
                page.stamp,
                command,
                self.item_id,
                item.revision,
                name="Edited together" if command == "edit" else None,
                category_id=category.id,
            )
            token = await self.run_phase("prepare", request=request)
            await self.run_phase("execute", token, request)
        item = await self.service.async_get(self.item_id)
        self.assertEqual((item.name, item.category_id), ("Edited together", category.id))

    async def test_read_only_scope_does_not_create_writer_and_invalid_requests_do_no_work(self):
        self.pairings.unpair("client-a")
        self.pairings.approve(self.principal, "client-a", frozenset({"board-profile"}), frozenset())
        with self.assertRaises(GatewayAuthorizationError):
            self.writer_session()
        for command in ("delete", "publish", "create", "credential", []):
            with self.assertRaises(LibraryError):
                replace(self.request, command=command)

    async def test_cancel_before_commit_retains_busy_worker_then_rolls_back(self):
        await self.blocked_commit("cancel")

    async def test_unpair_before_commit_rolls_back_and_service_remains_ready(self):
        await self.blocked_commit("unpair")

    async def test_principal_close_before_commit_rolls_back(self):
        await self.blocked_commit("principal")

    async def test_coordinator_suspend_before_commit_rolls_back(self):
        await self.blocked_commit("coordinator")

    async def blocked_commit(self, action):
        token = await self.run_phase("prepare")
        entered, release = threading.Event(), threading.Event()

        def block(_connection):
            entered.set()
            if not release.wait(5):
                raise AssertionError("Synthetic gate timed out")

        repository = await self.execute(lambda: self.repository.repository)
        repository._before_commit = block
        task = asyncio.create_task(self.run_phase("execute", token))
        try:
            async with asyncio.timeout(5):
                while not entered.is_set():
                    await asyncio.sleep(0.001)
            if action == "cancel":
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                with self.assertRaisesRegex(LibraryStorageError, "library_busy"):
                    await self.service.async_get(self.item_id)
            elif action == "unpair":
                self.pairings.unpair("client-a")
            elif action == "principal":
                self.principal.close()
            else:
                self.coordinator.active = False
                for fence in self.fences:
                    fence.retire()
            release.set()
            if action != "cancel":
                with self.assertRaises((LibraryError, GatewayAuthorizationError, ApprovalError)):
                    await task
            async with asyncio.timeout(5):
                while self.service._worker is not None:
                    await asyncio.sleep(0.001)
            self.assertEqual(self.service.state, "ready")
            self.assertEqual(
                (await self.service.async_get(self.item_id)).name, "Synthetic original"
            )
            self.assertIsNone(await self.service.async_reconcile(token))
        finally:
            release.set()
            repository._before_commit = lambda _connection: None
            if not task.done():
                await task

    async def test_service_replacement_retires_writer(self):
        await self.run_phase("prepare")
        with self.assertRaises(ApprovalError):
            await self.writer.perform(object(), self.request, "prepare")
        with self.assertRaises(ApprovalError):
            await self.run_phase("prepare")

    async def test_cancel_after_commit_has_original_receipt_without_replaying_edit(self):
        token = await self.run_phase("prepare")
        entered, release = threading.Event(), threading.Event()
        repository = await self.execute(lambda: self.repository.repository)

        def lost_reply():
            entered.set()
            if not release.wait(5):
                raise AssertionError("Synthetic gate timed out")

        repository._after_commit = lost_reply
        task = asyncio.create_task(self.run_phase("execute", token))
        try:
            async with asyncio.timeout(5):
                while not entered.is_set():
                    await asyncio.sleep(0.001)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            release.set()
            async with asyncio.timeout(5):
                while self.service._worker is not None:
                    await asyncio.sleep(0.001)
            result = await self.run_phase("reconcile", token, writer=self.writer_session())
            self.assertEqual(result.references, ((self.item_id, 2),))
            self.assertEqual((await self.service.async_get(self.item_id)).revision, 2)
        finally:
            release.set()
            repository._after_commit = lambda: None
            if not task.done():
                await task

    async def test_local_receipts_and_gateway_receipts_cannot_execute_each_other(self):
        token = await self.run_phase("prepare")
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            await self.service.async_execute(token, "rename", self.item_id, 1, "Synthetic renamed")
        local = await self.service.async_prepare("rename", self.item_id, 1, "Synthetic renamed")
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            await self.run_phase("execute", local)
        self.assertEqual((await self.service.async_get(self.item_id)).revision, 1)

    async def test_candidate_codec_emits_actual_sql_reservation_and_original_commit(self):
        import json

        from custom_components.vestahome.gateway_library_mutation_wire import (
            encode_response,
            read_request,
            read_response,
        )

        stamp = self.request.stamp
        wire = {
            "version": 1,
            "kind": "library-mutation",
            "request": "33333333-3333-4333-8333-333333333333",
            "phase": "prepare",
            "proposal": {
                "stamp": {
                    "version": 1,
                    "coordinator": stamp.coordinator,
                    "history": stamp.history,
                    "collection": stamp.collection,
                    "generation": str(stamp.generation),
                },
                "command": "rename",
                "identity": self.item_id,
                "revision": "1",
                "name": "Synthetic renamed",
                "category": None,
            },
            "token": None,
        }
        expected = read_request(json.dumps(wire).encode())
        token = await self.run_phase("prepare", request=expected.proposal)
        self.assertEqual(
            read_response(encode_response(expected, token), expected)["status"], "prepared"
        )
        wire["phase"] = "execute"
        wire["token"] = {
            "collection": token.collection_id,
            "sequence": str(token.sequence),
            "nonce": token.nonce,
        }
        expected = read_request(json.dumps(wire).encode())
        outcome = await self.run_phase("execute", token, expected.proposal)
        encoded = encode_response(expected, outcome)
        self.assertEqual(read_response(encoded, expected)["result"]["revision"], "2")
        await self.mutate("rename", self.item_id, 2, "Later value")
        wire["phase"] = "reconcile"
        expected = read_request(json.dumps(wire).encode())
        original = await self.run_phase("reconcile", token, expected.proposal)
        self.assertEqual(
            encode_response(expected, original).replace(b"reconcile", b"execute"), encoded
        )
