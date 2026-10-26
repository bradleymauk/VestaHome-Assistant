"""Real guarded stores/principals with isolated connection dispatch and no sockets."""

import asyncio
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_client_connection import GatewayClientConnection
from custom_components.vestahome.gateway_exchange import read_document as exchange_document
from custom_components.vestahome.gateway_ledger import _document
from custom_components.vestahome.gateway_pairing_json import read_document as pairing_document
from custom_components.vestahome.gateway_reconciliation import read_document as receipt_document
from custom_components.vestahome.gateway_sessions import GatewaySessions
from tests import test_gateway_authorization as authorization
from tests import test_gateway_guarded_ledger as guarded
from tests.test_gateway_exchange import REQUEST


class SessionTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = guarded.PollingWorkerLoop
    make_store = guarded.GuardedLedgerTests.make_store
    make_host = guarded.GuardedLedgerTests.make_host
    capture = guarded.GuardedLedgerTests.capture
    commit = guarded.GuardedLedgerTests.commit

    async def asyncSetUp(self):
        await guarded.GuardedLedgerTests.asyncSetUp(self)
        self.sessions = GatewaySessions(self.host)
        self.host.retire_grants = self.sessions.retire
        await self.commit()
        await self.coordinator.activate()
        self.client = GatewayClientConnection(self.sessions, self.principal)
        self.resume_request = _document(
            replace(
                self.request.request,
                operation="resume",
                epoch="1",
                revision="1",
            )
        )
        self.describe_request = {
            "version": 1,
            "kind": "describe-request",
            "client": "client-a",
            "challenge": "describe-a",
        }
        self.query = {
            "version": 1,
            "kind": "reconcile-request",
            "client": "client-a",
            "challenge": "lookup-a",
            "coordinator": self.identity.coordinator,
            "history": self.identity.history,
            "operationId": self.request.operation_id,
        }

    async def asyncTearDown(self):
        self.release.set()
        self.client.close()
        self.sessions.close()
        await guarded.GuardedLedgerTests.asyncTearDown(self)

    def payload(self, value):
        return json.dumps(value).encode()

    async def resume(self, connection_owner=None, **changes):
        return await (connection_owner or self.client).dispatch(
            self.payload(self.resume_request | changes),
            reviewed_identity=self.identity,
        )

    def admit(self, principal=None):
        return self.sessions.admit(principal or self.principal, "client-a", "content")

    async def test_describe_is_validated_server_identity_not_grant_activation(self):
        result = exchange_document(await self.client.dispatch(self.payload(self.describe_request)))
        self.assertEqual(result.coordinator, self.identity.coordinator)
        self.assertEqual(result.history, self.identity.history)
        self.assertEqual(result.challenge, "describe-a")
        with self.assertRaises(GatewayAuthorizationError):
            self.admit()
        self.coordinator.suspend()
        with self.assertRaises(ApprovalError):
            await self.client.dispatch(self.payload(self.describe_request))

    async def test_resume_exact_row_creates_only_connection_bound_runtime_grant(self):
        before = self.ledger.path.read_bytes()
        result = pairing_document(await self.resume())
        self.assertEqual(result.state, "resumed")
        self.admit().check()
        self.assertEqual(self.ledger.path.read_bytes(), before)
        with self.assertRaises(GatewayAuthorizationError):
            self.sessions.admit(self.principal, "client-a", "credential", "board-a")

    async def test_host_library_edit_requires_resume_and_fresh_read_then_reconciles_after_resume(
        self,
    ):
        from uuid import uuid4

        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
        from custom_components.vestahome.domain.message import LogicalMessage
        from custom_components.vestahome.gateway_library_mutations import LibraryMutationRequest
        from custom_components.vestahome.gateway_library_portable import PortableReadRequest
        from custom_components.vestahome.gateway_library_reader import LibraryReadRequest
        from custom_components.vestahome.gateway_library_request import LibraryRequest
        from custom_components.vestahome.library_installation import InstallationRepository
        from custom_components.vestahome.library_service import LibraryService

        service = LibraryService(
            InstallationRepository(self.root / "library" / "library.sqlite3"), self.execute
        )
        self.addAsyncCleanup(service.async_close)
        await service.async_start()
        token = await service.async_prepare(
            "create", "Synthetic save", SAVED_CATEGORY_ID, LogicalMessage.blank()
        )
        saved = await service.async_execute(
            token, "create", "Synthetic save", SAVED_CATEGORY_ID, LogicalMessage.blank()
        )
        page = await service.async_gateway_read(self.identity, LibraryReadRequest("categories"))
        proposal = LibraryMutationRequest(
            page.stamp, "rename", saved.references[0][0], 1, name="Synthetic rename"
        )
        with self.assertRaises(ApprovalError):
            await self.client.mutate_library(service, proposal, "prepare")
        await self.resume()
        with self.assertRaises(ApprovalError):
            await self.client.mutate_library(service, proposal, "prepare")
        read = LibraryRequest(PortableReadRequest(str(uuid4()), "categories"), None)
        await self.client.read_library_page(service, read)
        token = await self.client.mutate_library(service, proposal, "prepare")
        result = await self.client.mutate_library(service, proposal, "execute", token)
        await self.resume()
        self.assertEqual(
            await self.client.mutate_library(service, proposal, "reconcile", token), result
        )
        self.coordinator.suspend()
        with self.assertRaises(ApprovalError):
            await self.client.mutate_library(service, proposal, "reconcile", token)

    async def test_reconnect_must_explicitly_resume_and_old_close_cannot_retire_new_session(self):
        await self.resume()
        old_grant = self.admit()
        next_principal = await authorization.AuthorizationTests.bind(self)
        next_client = GatewayClientConnection(self.sessions, next_principal)
        try:
            with self.assertRaises(GatewayAuthorizationError):
                self.admit(next_principal)
            await self.resume(next_client)
            with self.assertRaises(GatewayAuthorizationError):
                old_grant.check()
            self.client.close()
            self.admit(next_principal).check()
        finally:
            next_client.close()

    async def test_resume_rejects_changed_identity_epoch_permissions_and_client(self):
        for changes in (
            {"epoch": "2", "revision": "2"},
            {"revision": "2"},
            {"client": "client-b"},
            {"scopes": ["content", "credential"]},
            {"boards": []},
            {"boards": ["board-b"]},
        ):
            with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
                await self.resume(**changes)
        for identity in (
            None,
            replace(self.identity, history="old-history"),
            replace(self.identity, revision=2),
        ):
            with self.assertRaises(ApprovalError):
                await self.client.dispatch(
                    self.payload(self.resume_request), reviewed_identity=identity
                )
        with self.assertRaises(GatewayAuthorizationError):
            self.admit()

    async def test_reconcile_returns_only_original_receipt_without_needing_active_grant(self):
        result = receipt_document(await self.client.dispatch(self.payload(self.query)))
        self.assertEqual(result.status, "committed")
        self.assertEqual(result.challenge, "lookup-a")
        self.assertEqual(result.review.challenge, self.request.challenge)
        self.assertEqual(result.operation_id, self.request.operation_id)
        with self.assertRaises(GatewayAuthorizationError):
            self.admit()

    async def test_foreign_principal_or_client_cannot_discover_original_receipt(self):
        response = receipt_document(
            await self.client.dispatch(self.payload(self.query | {"client": "other"}))
        )
        self.assertEqual(response.status, "unknown")
        self.assertIsNone(response.review)
        # A new trusted token identity for the same synthetic user inherits nothing.
        self.token.id = self.connection.refresh_token_id = "token-b"
        self.user.refresh_tokens = {self.token.id: self.token}
        other = await authorization.AuthorizationTests.bind(self)
        client = GatewayClientConnection(self.sessions, other)
        try:
            result = receipt_document(await client.dispatch(self.payload(self.query)))
            self.assertEqual(result.status, "unknown")
            with self.assertRaises(GatewayAuthorizationError):
                await self.resume(client)
        finally:
            client.close()

    async def test_snapshot_cancellation_retains_actual_io_and_never_activates_late(self):
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.resume())
        await self.entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.host.busy)
        with self.assertRaises(ApprovalError):
            await self.host.read()
        self.release.set()
        await self.host._pending
        with self.assertRaises(ApprovalError):
            self.host.expected()
        with self.assertRaises(GatewayAuthorizationError):
            self.admit()

    async def test_revoked_connection_cannot_deliver_resume(self):
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.resume())
        await self.entered.wait()
        self.auth.revoke()
        self.release.set()
        with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
            await task

    async def test_closed_connection_cannot_deliver_resume(self):
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.resume())
        await self.entered.wait()
        self.client.close()
        self.release.set()
        with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
            await task

    async def test_suspend_reactivate_never_revives_a_captured_session_grant(self):
        await self.resume()
        grant = self.admit()
        self.coordinator.suspend()
        await self.coordinator.activate()
        with self.assertRaises(ApprovalError):
            grant.check()
        with self.assertRaises(ApprovalError):
            self.admit()
        await self.resume()
        self.admit().check()

    async def test_strict_original_bytes_reject_duplicates_mutations_and_malformed_payloads(self):
        for payload in (
            b'{"version":1,"version":1}',
            b"\xff",
            b"[]",
            b" " * (384 * 1024 + 1),
            self.payload({"version": True}),
            self.payload(self.resume_request | {"extra": True}),
            self.payload(self.describe_request).replace(b'"client-a"', b'"client-a","client":"b"'),
        ):
            with self.assertRaises(ApprovalError):
                await self.client.dispatch(payload, reviewed_identity=self.identity)
        with patch.object(self.host, "commit", side_effect=AssertionError("never self-approve")):
            with self.assertRaises(ApprovalError):
                await self.client.dispatch(self.payload(REQUEST))

    async def test_changed_checkpoint_or_corrupt_ledger_fails_not_unknown(self):
        payload = self.ledger.path.read_bytes()
        self.ledger.path.write_bytes(b"synthetic-corrupt")
        with self.assertRaises(ApprovalError):
            await self.client.dispatch(self.payload(self.query))
        self.assertEqual(self.ledger.path.read_bytes(), b"synthetic-corrupt")
        self.ledger.path.write_bytes(payload)
        with self.assertRaises(ApprovalError):
            self.host.expected()

    async def test_request_overlap_is_denied_without_retargeting_pending_dispatch(self):
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.client.dispatch(self.payload(self.query)))
        await self.entered.wait()
        with self.assertRaises(ApprovalError):
            await self.client.dispatch(self.payload(self.describe_request))
        self.release.set()
        self.assertEqual(receipt_document(await task).status, "committed")

    async def test_receipts_remain_queryable_after_unpair_without_resuming_removed_grant(self):
        await self.resume()
        ledger = await self.host.snapshot(self.principal)
        request = replace(
            self.request,
            operation_id="operation-unpair",
            request=replace(self.request.request, operation="unpair", epoch="1", revision="1"),
        )
        review = self.reviews.capture(
            self.principal,
            request,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
            ledger=ledger,
        )
        await self.host.commit(self.reviews, self.principal, review, request)
        await self.coordinator.activate()
        result = receipt_document(
            await self.client.dispatch(
                self.payload(self.query | {"operationId": "operation-unpair"})
            )
        )
        self.assertEqual(result.result.state, "unpaired")
        with self.assertRaises(GatewayAuthorizationError):
            await self.resume()

    async def test_session_retirement_during_read_suppresses_old_generation_delivery(self):
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.client.dispatch(self.payload(self.query)))
        await self.entered.wait()
        self.sessions.retire()
        self.release.set()
        with self.assertRaises(ApprovalError):
            await task

    async def test_open_owns_the_bound_principal_and_close_releases_only_its_callbacks(self):
        from custom_components.vestahome.gateway_principal import HaPrincipal

        async def bind(hass, connection, owner, current):
            return await HaPrincipal.bind(
                hass,
                connection,
                owner,
                current,
                listen=hass.bus.async_listen,
                now=lambda: self.clock,
            )

        count = len(self.auth.callbacks)
        client = await GatewayClientConnection.open(
            self.hass,
            self.connection,
            self.sessions,
            lambda owner: owner is self.owner,
            bind=bind,
        )
        self.assertEqual(len(self.auth.callbacks), count + 1)
        await self.resume(client)
        client.close()
        client.close()
        self.assertEqual(len(self.auth.callbacks), count)
        with self.assertRaises(ApprovalError):
            await client.dispatch(self.payload(self.describe_request))

    async def test_wrong_thread_cleanup_cannot_mutate_loop_owned_principal_or_sessions(self):
        await self.resume()
        for close in (self.client.close, self.sessions.close):
            with self.assertRaises(ApprovalError):
                await self.execute(close)
        self.admit().check()
        self.assertFalse(self.client._closed)
        self.assertFalse(self.sessions._closed)

    async def test_read_only_snapshot_preserves_other_grants_and_busy_write_does_not_consume_review(
        self,
    ):
        await self.resume()
        grant = self.admit()
        ledger = await self.host.snapshot(self.principal)
        request = replace(
            self.request,
            operation_id="operation-unpair",
            request=replace(self.request.request, operation="unpair", epoch="1", revision="1"),
        )
        review = self.reviews.capture(
            self.principal,
            request,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
            ledger=ledger,
        )
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.client.dispatch(self.payload(self.query)))
        await self.entered.wait()
        try:
            grant.check()
            self.admit().check()
            self.assertEqual(self.coordinator.validated_identity, self.identity)
            with self.assertRaises(ApprovalError):
                await self.host.snapshot(self.principal)
            with self.assertRaises(ApprovalError):
                await self.host.commit(self.reviews, self.principal, review, request)
        finally:
            self.release.set()
            self.assertEqual(receipt_document(await task).status, "committed")
        result = await self.host.commit(self.reviews, self.principal, review, request)
        self.assertEqual(result.state, "unpaired")
