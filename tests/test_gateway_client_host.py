"""Dedicated client transport over real isolated stores; no HA, sockets or keys."""

import ast
import asyncio
import json
import unittest
from dataclasses import replace
from pathlib import Path

from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_client_frame import read_resume
from custom_components.vestahome.gateway_client_host import COMMAND, async_client
from custom_components.vestahome.gateway_exchange import MAX_BYTES, read_document
from custom_components.vestahome.gateway_ledger import _document
from custom_components.vestahome.gateway_management_host import STATE_KEY, retire_management
from custom_components.vestahome.gateway_principal import HaPrincipal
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
        self.manager.reject(self.reviewer, self.stage)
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

    async def send(self, value=None, *, raw=None, **fields):
        payload = raw if raw is not None else json.dumps(value or self.describe)
        await async_client(
            self.hass,
            self.connection,
            {"id": 1, "type": COMMAND, "payload": payload, **fields},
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

    async def test_unpair_staging_cannot_remove_registration_without_browser_approval(self):
        await self.commit()
        await self.coordinator.activate()
        submission = json.loads(self.payload)
        submission["operationId"] = "remove-a"
        submission["request"].update(operation="unpair", epoch="1", revision="1")
        result = read_document((await self.send(submission))[1].encode())
        self.assertEqual((result.operation, result.code), ("unpair", "uncertain"))
        ledger = await self.execute(self.ledger.load)
        self.assertEqual(len(ledger.approvals.rows), 1)
        self.assertEqual(len(ledger.receipts), 1)
        pending = self.manager.pending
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
