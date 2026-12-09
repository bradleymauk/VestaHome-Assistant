"""Dedicated client transport over real isolated stores; no HA, sockets or keys."""

import ast
import asyncio
import json
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome import gateway_client_host
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_client_frame import read_resume
from custom_components.vestahome.gateway_client_host import COMMAND, async_client
from custom_components.vestahome.gateway_exchange import MAX_BYTES, read_document
from custom_components.vestahome.gateway_ledger import _document
from custom_components.vestahome.gateway_library_request import read_request
from custom_components.vestahome.gateway_management import GatewayManagement
from custom_components.vestahome.gateway_management_host import STATE_KEY, retire_management
from custom_components.vestahome.gateway_principal import HaPrincipal
from custom_components.vestahome.gateway_unpair_store import UnpairReviewStore
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from custom_components.vestahome.library_host import LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from tests import test_gateway_guarded_ledger as guarded
from tests import test_gateway_management as management


class ClientTransportTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = guarded.PollingWorkerLoop
    make_store = guarded.GuardedLedgerTests.make_store
    make_host = guarded.GuardedLedgerTests.make_host
    capture = guarded.GuardedLedgerTests.capture
    commit = guarded.GuardedLedgerTests.commit
    bind = management.ManagementTests.bind

    async def asyncSetUp(self):
        await management.ManagementTests.asyncSetUp(self)
        await self.manager.reject(self.reviewer, self.stage)
        self.responses = []
        self.connection.send_result = lambda key, result: self.responses.append((key, result))
        self.connection.send_error = lambda key, code, message: self.responses.append(
            (key, code, message)
        )
        self.describe = {
            "version": 1,
            "kind": "describe-request",
            "client": "client-a",
            "challenge": "hello-a",
        }

    async def asyncTearDown(self):
        await management.ManagementTests.asyncTearDown(self)

    async def client_bind(self, hass, connection, owner, current):
        return await HaPrincipal.bind(
            hass, connection, owner, current, listen=hass.bus.async_listen, now=lambda: self.clock
        )

    async def send(self, value=None, *, raw=None, request_id=1, **fields):
        payload = raw if raw is not None else json.dumps(value or self.describe)
        await async_client(
            self.hass,
            self.connection,
            {"id": request_id, "type": COMMAND, "payload": payload, **fields},
            bind=self.client_bind,
        )
        return self.responses[-1] if self.responses else None

    async def prepare_resume(self):
        await self.commit()
        await self.coordinator.activate()
        request = _document(
            replace(self.request.request, operation="resume", epoch="1", revision="1")
        )
        return {
            "version": 1,
            "kind": "resume-request",
            "client": request["client"],
            "challenge": request["challenge"],
            "coordinator": self.identity.coordinator,
            "history": self.identity.history,
            "identityRevision": str(self.identity.revision),
            "request": request,
        }

    async def test_revoked_computer_can_retry_only_its_exact_saved_context(self):
        request = await self.prepare_resume()
        row = dict(user=self.principal.user_id, token=self.principal.token_id, approved=False)
        self.manager.computers = SimpleNamespace(
            snapshot=dict(version=1, restore_pending=False, computers={"client-a": row})
        )
        logger = "custom_components.vestahome.gateway_client_host"
        with self.assertLogs(logger, level="WARNING") as captured:
            self.assertEqual((await self.send(request))[1], "computer_approval_required")
            self.assertEqual(
                (await self.send(dict(request, history="foreign-history")))[1], "unconfirmed"
            )
        self.assertEqual(
            [record.getMessage() for record in captured.records],
            [
                "Saved Resume rejected: computer_approval_required",
                "Saved Resume rejected: installation_context_mismatch",
            ],
        )
        self.manager.computers.snapshot["restore_pending"] = True
        self.assertEqual((await self.send(request))[1], "unconfirmed")
        self.manager.computers.snapshot["restore_pending"] = False
        row["token"] = "other-token"
        self.assertEqual((await self.send(request))[1], "unconfirmed")
        row.update(token=self.principal.token_id, approved=True)
        with self.assertNoLogs(logger, level="DEBUG"):
            self.assertEqual(json.loads((await self.send(request))[1])["kind"], "resume-result")

    async def test_saved_resume_epoch_rejection_logs_only_a_fixed_reason(self):
        frame = await self.prepare_resume()
        frame["request"]["epoch"] = "2"
        frame["request"]["revision"] = "2"
        logger = "custom_components.vestahome.gateway_client_host"
        with self.assertLogs(logger, level="WARNING") as captured:
            self.assertEqual((await self.send(frame))[1], "unconfirmed")
        [record] = captured.records
        self.assertEqual(record.getMessage(), "Saved Resume rejected: approval_epoch_mismatch")
        self.assertIsNone(record.exc_info)

    async def test_approval_watch_wakes_on_reapproval_without_resuming(self):
        request = await self.prepare_resume()
        row = dict(user=self.principal.user_id, token=self.principal.token_id, approved=False)
        attached = asyncio.Event()
        listeners = set()

        def add(listener):
            listeners.add(listener)
            attached.set()
            return lambda: listeners.remove(listener)

        self.manager.computers = SimpleNamespace(
            snapshot=dict(version=1, restore_pending=False, computers={"client-a": row}),
            library=SimpleNamespace(refresh_changes=SimpleNamespace(add=add, closed=False)),
        )
        self.assertEqual(
            (await self.send(dict(request, kind="approval-watch", history="foreign-history")))[1],
            "unconfirmed",
        )
        self.assertFalse(attached.is_set())
        watch = asyncio.create_task(self.send(dict(request, kind="approval-watch")))
        try:
            await asyncio.wait_for(attached.wait(), 1)
            self.assertFalse(watch.done())
            row["approved"] = True
            for listener in tuple(listeners):
                listener({"computers"})
            self.assertEqual(
                json.loads((await asyncio.wait_for(watch, 1))[1]), {"kind": "approval-ready"}
            )
            self.assertEqual(listeners, set())
            self.assertFalse(self.manager.sessions._sessions)
            self.assertEqual(json.loads((await self.send(request))[1])["kind"], "resume-result")
        finally:
            watch.cancel()
            await asyncio.gather(watch, return_exceptions=True)

    async def test_pairing_context_is_read_only_correlated_and_creates_no_approval(self):
        value = {
            "version": 1,
            "kind": "pairing-context-request",
            "client": "client-a",
            "challenge": "context-a",
        }
        response = json.loads((await self.send(value))[1])
        self.assertEqual(
            set(response),
            {
                "version",
                "kind",
                "client",
                "challenge",
                "coordinator",
                "history",
                "identityRevision",
                "registryRevision",
            },
        )
        self.assertEqual(response["kind"], "pairing-context-result")
        self.assertEqual((response["client"], response["challenge"]), ("client-a", "context-a"))
        self.assertEqual(response["registryRevision"], "0")
        self.assertEqual(response["identityRevision"], str(self.identity.revision))
        self.assertEqual(self.sessions._sessions, {})
        self.assertFalse(self.ledger.directory.exists())

    async def test_context_lookup_cannot_deliver_after_token_revocation(self):
        self.entered.clear()
        self.release.clear()
        before = len(self.responses)
        task = asyncio.create_task(
            self.send(
                {
                    "version": 1,
                    "kind": "pairing-context-request",
                    "client": "client-a",
                    "challenge": "context-a",
                }
            )
        )
        try:
            await asyncio.wait_for(self.entered.wait(), 5)
            self.auth.revoke_token(self.token.id)
        finally:
            self.release.set()
            await task
        self.assertFalse(any(len(value) == 2 for value in self.responses[before:]))

    def test_context_request_rejects_duplicate_unknown_unicode_and_bad_correlation(self):
        from custom_components.vestahome.gateway_pairing_context import read_request

        value = {
            "version": 1,
            "kind": "pairing-context-request",
            "client": "client-a",
            "challenge": "context-a",
        }
        self.assertIsNotNone(read_request(json.dumps(value).encode()))
        for changed in (
            value | {"version": True},
            value | {"extra": 0},
            value | {"client": ""},
            value | {"challenge": "\ud800"},
        ):
            self.assertIsNone(read_request(json.dumps(changed).encode()))
        for data in (
            b"\xff",
            b"[]",
            b" " * 4097,
            b"[" * 10000,
            b'{"x":NaN}',
            json.dumps(value).encode().replace(b'"version":', b'"version":1,"version":'),
        ):
            self.assertIsNone(read_request(data))

    def test_context_result_rejects_authority_overrides_and_noncanonical_metadata(self):
        from custom_components.vestahome.gateway_pairing_context import read_result

        value = {
            "version": 1,
            "kind": "pairing-context-result",
            "client": "client-a",
            "challenge": "challenge-a",
            "coordinator": "coordinator-a",
            "history": "history-a",
            "identityRevision": "1",
            "registryRevision": "0",
        }
        self.assertIsNotNone(read_result(json.dumps(value).encode(), "client-a", "challenge-a"))
        for changed in (
            value | {"version": True},
            value | {"origin": "https://other.invalid/"},
            value | {"registryRevision": "9223372036854775808"},
            value | {"identityRevision": "0"},
            value | {"history": "coordinator-a"},
            value | {"client": "other"},
            value | {"challenge": "\ud800"},
        ):
            self.assertIsNone(read_result(json.dumps(changed).encode(), "client-a", "challenge-a"))
        for data in (
            b"\xff",
            b"[]",
            b" " * 4097,
            b"[" * 10000,
            b'{"x":NaN}',
            json.dumps(value).encode().replace(b'"version":', b'"version":1,"version":'),
        ):
            self.assertIsNone(read_result(data, "client-a", "challenge-a"))

    async def attach_library(self):
        library = LibraryHost(
            InstallationRepository(self.root / "library" / "library.sqlite3"), self.execute
        )
        self.hass.data[LIBRARY_KEY] = library
        self.addAsyncCleanup(library.service.async_close)
        await library.async_start()
        self.assertEqual(library.service.state, "ready")
        return library

    def library_request(self, stamp=None, page="categories", after=None):
        return {
            "version": 1,
            "kind": "library-read",
            "request": "11111111-1111-4111-8111-111111111111",
            "page": page,
            "after": after,
            "stamp": stamp,
        }

    async def test_resumed_connection_reads_real_portable_sql_pages_and_pins_stamp(self):
        await self.attach_library()
        await self.send(await self.prepare_resume())
        holder = next(iter(self.manager.clients))
        principal = holder.client.principal
        first = json.loads((await self.send(self.library_request()))[1])
        self.assertEqual(first["kind"], "categories")
        self.assertEqual(first["stamp"]["history"], self.identity.history)
        second = json.loads((await self.send(self.library_request(first["stamp"], "boards")))[1])
        self.assertEqual(second["stamp"], first["stamp"])
        self.assertTrue(second["entries"])
        self.assertIs(holder.client.principal, principal)
        repeated = json.loads((await self.send(self.library_request(first["stamp"])))[1])
        self.assertEqual(repeated["stamp"], first["stamp"])
        self.assertEqual(len(self.manager.clients), 1)

    async def mutation_fixture(self):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
        from custom_components.vestahome.domain.message import LogicalMessage

        library = await self.attach_library()
        service = library.service
        token = await service.async_prepare(
            "create", "Synthetic original", SAVED_CATEGORY_ID, LogicalMessage.blank()
        )
        saved = await service.async_execute(
            token, "create", "Synthetic original", SAVED_CATEGORY_ID, LogicalMessage.blank()
        )
        await self.send(await self.prepare_resume())
        page = json.loads((await self.send(self.library_request()))[1])
        request = {
            "version": 1,
            "kind": "library-mutation",
            "request": "33333333-3333-4333-8333-333333333333",
            "phase": "prepare",
            "proposal": {
                "stamp": page["stamp"],
                "command": "rename",
                "identity": saved.references[0][0],
                "revision": "1",
                "name": "Synthetic renamed",
                "category": None,
            },
            "token": None,
        }
        return library, request

    async def test_typed_mutations_use_real_sql_and_reconcile_original_without_replay(self):
        from custom_components.vestahome.gateway_library_mutation_wire import (
            read_request,
            read_response,
        )

        library, request = await self.mutation_fixture()
        prepared = json.loads((await self.send(request))[1])
        self.assertEqual(prepared["status"], "prepared")
        self.assertIsNotNone(
            read_response(json.dumps(prepared).encode(), read_request(json.dumps(request).encode()))
        )
        request.update(phase="execute", token=prepared["token"])
        result = json.loads((await self.send(request))[1])
        self.assertEqual(result["status"], "committed")
        self.assertEqual(result["result"]["revision"], "2")
        self.assertEqual(
            (await library.service.async_get(request["proposal"]["identity"])).name,
            "Synthetic renamed",
        )
        self.assertEqual(json.loads((await self.send(request))[1]), result)
        request["phase"] = "reconcile"
        lookup = json.loads((await self.send(request))[1])
        self.assertEqual(lookup["result"], result["result"])

    async def test_typed_conflict_and_mismatched_receipt_are_fixed_private_safe_failures(self):
        library, request = await self.mutation_fixture()
        prepared = json.loads((await self.send(request))[1])
        token = await library.service.async_prepare(
            "rename", request["proposal"]["identity"], 1, "Concurrent"
        )
        await library.service.async_execute(
            token, "rename", request["proposal"]["identity"], 1, "Concurrent"
        )
        request.update(phase="execute", token=prepared["token"])
        result = json.loads((await self.send(request))[1])
        self.assertEqual(
            (result["status"], result["code"], result["result"]), ("failed", "conflict", None)
        )
        request["proposal"]["name"] = "Different proposal"
        result = json.loads((await self.send(request))[1])
        self.assertEqual(result["code"], "invalid")
        self.assertNotIn("Concurrent", json.dumps(result))
        self.assertEqual(library.service.state, "ready")

    async def test_library_replacement_before_mutation_commit_rolls_back_and_suppresses_delivery(
        self,
    ):
        library, request = await self.mutation_fixture()
        prepared = json.loads((await self.send(request))[1])
        request.update(phase="execute", token=prepared["token"])
        self.entered.clear()
        self.release.clear()
        before = len(self.responses)
        task = asyncio.create_task(self.send(request))
        try:
            await asyncio.wait_for(self.entered.wait(), 5)
            self.hass.data.pop(LIBRARY_KEY)
        finally:
            self.release.set()
            await task
        self.assertFalse(any(len(value) == 2 for value in self.responses[before:]))
        self.assertEqual(
            (await library.service.async_get(request["proposal"]["identity"])).revision, 1
        )
        self.assertEqual(library.service.state, "ready")

    async def test_library_shutdown_before_mutation_commit_retires_worker_permit(self):
        library, request = await self.mutation_fixture()
        prepared = json.loads((await self.send(request))[1])
        request.update(phase="execute", token=prepared["token"])
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.send(request))
        try:
            await asyncio.wait_for(self.entered.wait(), 5)
            library.service.begin_shutdown()
        finally:
            self.release.set()
            await task
        self.assertEqual(library.service._gateway_fences, set())
        item = await self.execute(
            lambda: library.service._repository.repository.get(request["proposal"]["identity"])
        )
        self.assertEqual(item.revision, 1)

    async def test_typed_mutation_without_same_socket_resume_never_invokes_worker(self):
        from unittest.mock import patch

        library, request = await self.mutation_fixture()
        next(iter(self.manager.clients)).close()
        with patch.object(library.service, "async_gateway_mutation") as worker:
            response = await self.send(request)
            self.assertEqual(response[1], "unconfirmed")
            worker.assert_not_called()

    async def test_cancelled_typed_mutation_retains_sql_and_rolls_back_without_late_delivery(self):
        library, request = await self.mutation_fixture()
        prepared = json.loads((await self.send(request))[1])
        request.update(phase="execute", token=prepared["token"])
        self.entered.clear()
        self.release.clear()
        before = len(self.responses)
        task = asyncio.create_task(self.send(request))
        try:
            await asyncio.wait_for(self.entered.wait(), 5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertIsNotNone(library.service._worker)
            self.assertEqual(self.manager.clients, set())
        finally:
            self.release.set()
            async with asyncio.timeout(5):
                while library.service._worker is not None:
                    await asyncio.sleep(0.001)
        self.assertFalse(any(len(value) == 2 for value in self.responses[before:]))
        self.assertEqual(
            (await library.service.async_get(request["proposal"]["identity"])).revision, 1
        )

    async def test_library_read_without_resume_never_invokes_worker(self):
        library = await self.attach_library()
        from unittest.mock import patch

        with patch.object(library.service, "async_gateway_portable_read") as read:
            result = await self.send(self.library_request())
        self.assertEqual(result[1], "unconfirmed")
        read.assert_not_called()
        self.assertEqual(self.manager.clients, set())

    async def test_library_stamp_mismatch_closes_connection_without_empty_success(self):
        await self.attach_library()
        await self.send(await self.prepare_resume())
        first = json.loads((await self.send(self.library_request()))[1])
        stamp = first["stamp"] | {"generation": str(int(first["stamp"]["generation"]) + 1)}
        result = await self.send(self.library_request(stamp, "boards"))
        self.assertEqual(result[1], "unconfirmed")
        self.assertEqual(self.manager.clients, set())
        self.assertEqual(self.sessions._sessions, {})

    async def test_library_revocation_during_retained_worker_suppresses_private_reply(self):
        await self.attach_library()
        await self.send(await self.prepare_resume())
        self.entered.clear()
        self.release.clear()
        before = len(self.responses)
        task = asyncio.create_task(self.send(self.library_request()))
        try:
            await asyncio.wait_for(self.entered.wait(), 5)
            self.auth.revoke_token(self.token.id)
        finally:
            self.release.set()
            await task
        self.assertFalse(any(len(value) == 2 for value in self.responses[before:]))
        self.assertEqual(self.manager.clients, set())

    async def test_replaced_library_owner_cannot_deliver_a_late_page(self):
        await self.attach_library()
        await self.send(await self.prepare_resume())
        self.entered.clear()
        self.release.clear()
        before = len(self.responses)
        task = asyncio.create_task(self.send(self.library_request()))
        try:
            await asyncio.wait_for(self.entered.wait(), 5)
            self.hass.data.pop(LIBRARY_KEY)
        finally:
            self.release.set()
            await task
        self.assertFalse(any(len(value) == 2 for value in self.responses[before:]))
        self.assertEqual(self.manager.clients, set())

    def test_library_request_rejects_mutations_duplicates_malformed_and_unpinned_cursors(self):
        value = self.library_request()
        self.assertIsNotNone(read_request(json.dumps(value).encode()))
        for changed in (
            value | {"version": True},
            value | {"extra": 0},
            value | {"page": "delete"},
            value | {"request": "00000000-0000-0000-0000-000000000000"},
            value | {"page": "boards"},
            value | {"stamp": {}},
            value | {"after": "11111111-1111-4111-8111-111111111111"},
            value | {"request": "\ud800"},
        ):
            self.assertIsNone(read_request(json.dumps(changed).encode()))
        for raw in (
            b"\xff",
            b"[]",
            b'{"x":NaN}',
            b"[" * 10000,
            b" " * 4097,
            json.dumps(value).encode().replace(b'"version":', b'"version":1,"version":'),
        ):
            self.assertIsNone(read_request(raw))

    async def test_default_no_provider_is_fixed_unavailable_and_creates_nothing(self):
        self.hass.data.pop(STATE_KEY)
        result = await self.send()
        self.assertEqual(result[1], "unavailable")
        self.assertFalse(self.ledger.directory.exists())
        self.assertEqual(self.manager.clients, set())

    async def test_describe_retains_one_exact_principal_without_grants(self):
        result = await self.send()
        self.assertIsInstance(result[1], str)
        self.assertEqual(read_document(result[1].encode()).history, self.identity.history)
        holder = next(iter(self.manager.clients))
        principal = holder.client.principal
        await self.send()
        self.assertIs(next(iter(self.manager.clients)).client.principal, principal)
        with self.assertRaises(GatewayAuthorizationError):
            self.sessions.admit(principal, "client-a", "content")

    async def test_mutation_stages_independent_review_and_returns_only_uncertainty(self):
        result = await self.send(raw=self.payload.decode())
        failure = read_document(result[1].encode())
        self.assertEqual((failure.kind, failure.code), ("failure", "uncertain"))
        pending = self.manager.pending
        self.assertEqual(pending.state, "requested")
        self.assertFalse(self.ledger.directory.exists())
        reviewed = await self.manager.review(
            self.reviewer,
            pending.identity,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
        )
        await self.manager.approve(
            self.reviewer, pending.identity, reviewed["pending"]["confirmation"]
        )
        self.assertEqual(len((await self.execute(self.ledger.load)).receipts), 1)
        self.assertEqual(self.sessions._sessions, {})

    async def test_second_mutation_is_not_queued_replayed_or_committed(self):
        await self.send(raw=self.payload.decode())
        original = self.manager.pending
        result = await self.send(raw=self.payload.decode())
        self.assertEqual(result[1], "unconfirmed")
        self.assertIs(self.manager.pending, original)
        self.assertFalse(self.ledger.directory.exists())

    async def test_explicit_resume_binds_history_and_retains_exact_connection_grant(self):
        frame = await self.prepare_resume()
        before = self.ledger.path.read_bytes()
        result = read_resume((await self.send(frame))[1].encode())
        self.assertEqual((result.kind, result.message.state), ("resume-result", "resumed"))
        holder = next(iter(self.manager.clients))
        self.sessions.admit(holder.client.principal, "client-a", "content").check()
        self.assertEqual(before, self.ledger.path.read_bytes())
        for notification in self.connection.subscriptions.values():
            notification()
        self.connection.subscriptions.clear()
        await asyncio.sleep(0)
        self.assertEqual(self.manager.clients, set())
        self.assertEqual(self.sessions._sessions, {})

    async def test_changed_history_revision_or_bare_resume_cannot_activate(self):
        frame = await self.prepare_resume()
        for value in (
            frame | {"history": "foreign"},
            frame | {"identityRevision": "2"},
            frame["request"],
        ):
            self.assertEqual((await self.send(value))[1], "unconfirmed")
            self.assertEqual(self.sessions._sessions, {})

    async def test_reconcile_retrieves_only_original_receipt_without_resume(self):
        await self.commit()
        await self.coordinator.activate()
        query = {
            "version": 1,
            "kind": "reconcile-request",
            "client": self.request.client,
            "challenge": "lookup-a",
            "coordinator": self.identity.coordinator,
            "history": self.identity.history,
            "operationId": self.request.operation_id,
        }
        response = json.loads((await self.send(query))[1])
        self.assertEqual(response["status"], "committed")
        self.assertEqual(self.sessions._sessions, {})

    async def test_duplicate_unknown_fields_surrogates_and_budgets_are_fixed_errors(self):
        for raw in (
            '{"version":1,"version":1}',
            self.payload.decode().replace('"request":', '"request":{},"request":'),
            "\ud800",
            " " * (MAX_BYTES + 1),
            "é" * MAX_BYTES,
        ):
            result = await self.send(raw=raw)
            self.assertIn(result[1], ("invalid_format", "unconfirmed"))
            self.assertEqual(len(result), 3)
        self.assertEqual((await self.send(extra="private-value"))[1], "invalid_format")
        self.assertNotIn("private-value", repr(self.responses))
        self.assertIsNone(self.manager.pending)

    async def test_normal_browser_cannot_bind_as_client(self):
        self.connection.refresh_token_id = self.browser_token.id
        self.assertEqual((await self.send())[1], "unconfirmed")
        self.assertEqual(self.manager.clients, set())
        self.connection.refresh_token_id = self.token.id

    async def test_concurrent_binding_is_busy_and_disconnect_drops_late_reply(self):
        self.auth.entered.clear()
        self.auth.release.clear()
        task = asyncio.create_task(self.send())
        await self.auth.entered.wait()
        self.assertEqual((await self.send())[1], "busy")
        count = len(self.responses)
        for notification in self.connection.subscriptions.values():
            notification()
        self.connection.subscriptions.clear()
        self.auth.release.set()
        await task
        self.assertEqual(len(self.responses), count)
        self.assertEqual(self.manager.clients, set())

    async def test_rotation_preview_does_not_hold_primary_mutation_admission(self):
        await self.verify_preview_does_not_hold_primary_admission(
            {
                "version": 2,
                "op": "rotation_get",
                "collection": "11111111-1111-4111-8111-111111111111",
                "identity": "22222222-2222-4222-8222-222222222222",
            }
        )

    async def test_bounded_board_preview_does_not_hold_primary_mutation_admission(self):
        identities = [f"22222222-2222-4222-8222-{index:012d}" for index in range(1, 6)]
        preview = {
            "version": 2,
            "op": "get_boards",
            "generation": "1",
            "identities": identities[:4],
            "presentation": True,
        }
        await self.verify_preview_does_not_hold_primary_admission(preview)
        self.assertEqual(
            (await self.send(dict(preview, identities=identities), rotation_preview=True))[1],
            "invalid_format",
        )
        self.assertEqual(
            (await self.send(dict(preview, generation="bad"), rotation_preview=True))[1],
            "invalid_format",
        )

    async def test_flagship_exact_board_preview_does_not_hold_primary_admission(self):
        await self.verify_preview_does_not_hold_primary_admission(
            {
                "version": 2,
                "op": "get",
                "identity": "22222222-2222-4222-8222-222222222222",
                "presentation": True,
            }
        )

    async def test_note_schedule_point_preview_does_not_hold_primary_admission(self):
        await self.verify_preview_does_not_hold_primary_admission(
            {
                "version": 2,
                "product": "Note",
                "op": "schedule_get",
                "collection": "11111111-1111-4111-8111-111111111111",
                "id": "22222222-2222-4222-8222-222222222222",
                "generation": "1",
            }
        )

    async def verify_preview_does_not_hold_primary_admission(self, preview):
        _, mutation = await self.mutation_fixture()
        self.assertEqual((await self.send(mutation, rotation_preview=True))[1], "invalid_format")
        entered, release = asyncio.Event(), asyncio.Event()
        dispatch = gateway_client_host._dispatch

        async def hold_preview(manager, client, payload, library, current, closed):
            if json.loads(payload).get("op") == preview["op"]:
                current()
                entered.set()
                await release.wait()
                return b'{"version":2,"result":{}}'
            return await dispatch(manager, client, payload, library, current, closed)

        with patch.object(gateway_client_host, "_dispatch", hold_preview):
            task = asyncio.create_task(self.send(preview, request_id=2, rotation_preview=True))
            try:
                await asyncio.wait_for(entered.wait(), 1)
                self.assertEqual(
                    (await self.send(preview, request_id=3, rotation_preview=True))[1], "busy"
                )
                prepared = json.loads((await self.send(mutation, request_id=4))[1])
                execution = dict(mutation, phase="execute", token=prepared["token"])
                committed = json.loads((await self.send(execution, request_id=5))[1])
                self.assertEqual(committed["status"], "committed")
                self.assertFalse(task.done())
            finally:
                release.set()
                await asyncio.wait_for(task, 1)
        self.assertEqual(self.responses[-1], (2, '{"version":2,"result":{}}'))

    async def test_cancellation_during_resume_drops_owner_without_late_activation(self):
        frame = await self.prepare_resume()
        await self.send()
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.send(frame))
        await self.entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.release.set()
        await self.host.async_stop()
        self.assertEqual(self.manager.clients, set())
        self.assertEqual(self.sessions._sessions, {})

    async def test_provider_replacement_closes_client_subscriptions_and_runtime_grants(self):
        await self.send(await self.prepare_resume())
        retire_management(self.hass)
        self.assertEqual(self.manager.clients, set())
        self.assertEqual(self.sessions._sessions, {})
        self.assertEqual(
            self.connection.subscriptions, {self.principal._key: self.principal._notification}
        )

    async def test_revocation_during_receipt_io_suppresses_private_reply(self):
        await self.commit()
        await self.coordinator.activate()
        await self.send()
        query = {
            "version": 1,
            "kind": "reconcile-request",
            "client": self.request.client,
            "challenge": "lookup-a",
            "coordinator": self.identity.coordinator,
            "history": self.identity.history,
            "operationId": self.request.operation_id,
        }
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.send(query))
        await self.entered.wait()
        self.auth.revoke_token(self.token.id)
        self.release.set()
        await task
        self.assertEqual(self.responses[-1][1], "unconfirmed")
        self.assertEqual(self.manager.clients, set())
        self.assertEqual(len((await self.execute(self.ledger.load)).receipts), 1)

    async def test_client_capacity_and_stopping_deny_before_binding(self):
        original = self.manager.clients
        self.manager.clients = set(range(8))
        try:
            self.assertEqual((await self.send())[1], "busy")
        finally:
            self.manager.clients = original
        self.hass.is_stopping = True
        self.assertEqual((await self.send())[1], "unavailable")
        self.assertEqual(self.manager.clients, set())
        self.assertFalse(self.ledger.directory.exists())

    async def test_denied_unpair_survives_restart_and_cannot_be_restored(self):
        await self.commit()
        await self.coordinator.activate()
        store = UnpairReviewStore(self.root / "unpair-review.json", self.execute)
        self.manager.unpair_store = store
        submission = json.loads(self.payload)
        submission["operationId"] = "remove-a"
        submission["request"].update(operation="unpair", epoch="1", revision="1")
        await self.send(submission)
        query = {key: value for key, value in submission.items() if key != "request"}
        query.update(kind="reconcile-request", challenge="fresh-lookup")
        self.assertEqual(json.loads((await self.send(query))[1])["status"], "unknown")
        await self.manager.reject(self.reviewer, self.manager.pending.identity)
        self.assertEqual(json.loads((await self.send(query))[1])["status"], "denied")
        for transport in tuple(self.manager.clients):
            transport.close()
        self.manager = self.hass.data[STATE_KEY] = GatewayManagement(self.manager.sessions)
        self.manager.unpair_store = UnpairReviewStore(store.path, self.execute)
        self.token.created_at = datetime.now(UTC)
        await self.manager.restore_pending_unpair(self.hass, lambda owner: owner is self.owner)
        self.assertIsNone(self.manager.pending)
        self.assertEqual(json.loads((await self.send(query))[1])["status"], "denied")
        self.assertEqual(
            json.loads((await self.send(query | {"client": "different"}))[1])["status"], "unknown"
        )
        self.assertEqual((await self.send(submission))[1], "unconfirmed")
        self.assertIsNone(self.manager.pending)
        await self.send(submission | {"operationId": "remove-b"})
        self.assertIsNotNone(self.manager.pending)
        self.assertEqual(len((await self.execute(self.ledger.load)).approvals.rows), 1)

    async def test_unpair_staging_cannot_remove_registration_without_browser_approval(self):
        await self.commit()
        await self.coordinator.activate()
        store = UnpairReviewStore(self.root / "unpair-review.json", self.execute)
        self.manager.unpair_store = store
        notifications = []
        self.manager.notify_unpair = notifications.append
        submission = json.loads(self.payload)
        submission["operationId"] = "remove-a"
        submission["request"].update(operation="unpair", epoch="1", revision="1")
        result = read_document((await self.send(submission))[1].encode())
        self.assertEqual((result.operation, result.code), ("unpair", "uncertain"))
        ledger = await self.execute(self.ledger.load)
        self.assertEqual(len(ledger.approvals.rows), 1)
        self.assertEqual(len(ledger.receipts), 1)
        original = self.manager.pending.identity
        await self.manager.review(
            self.reviewer,
            original,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
        )
        self.manager._discard()
        for transport in tuple(self.manager.clients):
            transport.close()
        self.manager = self.hass.data[STATE_KEY] = GatewayManagement(self.manager.sessions)
        self.manager.unpair_store = UnpairReviewStore(store.path, self.execute)
        self.manager.notify_unpair = notifications.append
        self.token.created_at = datetime.now(UTC)
        await self.manager.restore_pending_unpair(self.hass, lambda owner: owner is self.owner)
        pending = self.manager.pending
        self.assertNotEqual(pending.identity, original)
        self.assertIsNone(self.manager.status(self.reviewer)["pending"]["confirmation"])
        self.assertEqual(notifications, [True, False, True])
        reviewed = await self.manager.review(
            self.reviewer,
            pending.identity,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
        )
        await self.manager.approve(
            self.reviewer, pending.identity, reviewed["pending"]["confirmation"]
        )
        ledger = await self.execute(self.ledger.load)
        self.assertEqual(len(ledger.approvals.rows), 0)
        self.assertEqual(len(ledger.receipts), 2)
        self.assertIsNone(await store.async_load())


class ClientFrameTests(unittest.TestCase):
    def test_strict_resume_shapes_counters_correlation_and_duplicate_rejection(self):
        request = {
            "version": 1,
            "kind": "request",
            "operation": "resume",
            "coordinator": "coord-a",
            "client": "client-a",
            "challenge": "challenge-a",
            "epoch": "1",
            "revision": "1",
            "review": "review-a",
            "scopes": ["content"],
            "boards": [],
        }
        value = {
            "version": 1,
            "kind": "resume-request",
            "client": "client-a",
            "challenge": "challenge-a",
            "coordinator": "coord-a",
            "history": "history-a",
            "identityRevision": "1",
            "request": request,
        }

        def encode(item):
            return json.dumps(item).encode()

        self.assertIsNotNone(read_resume(encode(value)))
        for revision in (None, True, 1, "0", "01", "9223372036854775808"):
            self.assertIsNone(read_resume(encode(value | {"identityRevision": revision})))
        for changed in (
            value | {"version": True},
            value | {"extra": 1},
            value | {"history": ""},
            value | {"kind": []},
            value | {"request": request | {"client": "other"}},
            value | {"request": request | {"operation": "pair"}},
        ):
            self.assertIsNone(read_resume(encode(changed)))
        for raw in (
            b"\xff",
            b"[]",
            b'{"x":NaN}',
            b"[" * 10000,
            b" " * (MAX_BYTES + 1),
            encode(value).replace(b'"history":', b'"history":"other","history":'),
            encode(value).replace(b'"epoch":', b'"epoch":"2","epoch":'),
        ):
            self.assertIsNone(read_resume(raw))

    def test_actual_adapter_requires_admin_before_scheduling_and_is_registered_once(self):
        root = Path(__file__).resolve().parents[1] / "custom_components/vestahome"
        tree = ast.parse((root / "gateway_client_websocket.py").read_text(encoding="utf-8"))
        handler = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef))
        self.assertEqual(
            [
                ast.unparse(item.func if isinstance(item, ast.Call) else item)
                for item in handler.decorator_list
            ],
            [
                "websocket_api.websocket_command",
                "websocket_api.require_admin",
                "websocket_api.async_response",
            ],
        )
        source = (root / "gateway_management_websocket.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("async_register_command(hass, websocket_gateway_client)"), 1)
        self.assertNotIn("GatewayManagement(", source)
