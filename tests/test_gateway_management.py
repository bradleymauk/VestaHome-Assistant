"""Independent browser review, guarded stores and management adapter without HA/network."""

import ast
import asyncio
import json
import time
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_client_connection import GatewayClientConnection
from custom_components.vestahome.gateway_ledger import _document
from custom_components.vestahome.gateway_management import GatewayManagement
from custom_components.vestahome.gateway_management_host import (
    COMMAND,
    STATE_KEY,
    async_manage,
    retire_management,
)
from custom_components.vestahome.gateway_reviewer import HaReviewer
from custom_components.vestahome.gateway_sessions import GatewaySessions
from tests import test_gateway_authorization as authorization
from tests import test_gateway_guarded_ledger as guarded


class MultiAuth(authorization.FakeAuth):
    def __init__(self, user, token):
        super().__init__(user, token)
        self.tokens = {token.id: token}
        self.by_token = {}

    def async_get_refresh_token(self, token_id):
        return self.tokens.get(token_id)

    def async_register_revoke_token_callback(self, token_id, callback):
        self.callbacks.add(callback)
        self.by_token.setdefault(token_id, set()).add(callback)

        def remove():
            self.callbacks.discard(callback)
            self.by_token[token_id].discard(callback)

        return remove

    def revoke_token(self, token_id):
        self.tokens.pop(token_id, None)
        for callback in tuple(self.by_token.get(token_id, ())):
            callback()


class ManagementTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = guarded.PollingWorkerLoop
    make_store = guarded.GuardedLedgerTests.make_store
    make_host = guarded.GuardedLedgerTests.make_host
    pause = guarded.GuardedLedgerTests.pause
    worker_wait = guarded.GuardedLedgerTests.worker_wait

    async def test_cancel_approved_attempt_revokes_its_delivered_credential(self):
        from custom_components.vestahome.guided_enrollment import (
            STATE_KEY as enrollment_key,
        )
        from custom_components.vestahome.guided_enrollment import (
            EnrollmentConsent,
            PendingEnrollments,
        )
        from tests.test_guided_enrollment import payload

        records = self.hass.data[enrollment_key] = PendingEnrollments(lambda: 0)
        pending = records.begin(payload())
        proof = json.dumps(
            dict(
                version=1,
                operation=str(pending.request.operation),
                request=str(pending.request_id),
                signature="c3ludGhldGlj",
            )
        ).encode()
        records.prove(proof, lambda *_: True)
        self.manager.computers = SimpleNamespace(snapshot={"revision": 4, "restore_pending": False})
        approved = records.approve(
            str(pending.request_id),
            EnrollmentConsent(self.reviewer.user_id, self.reviewer.token_id, 4),
        )
        records.record_delivery(approved, self.token.id)
        self.auth.async_remove_refresh_token = lambda token: self.auth.revoke_token(token.id)
        await self.send("enrollment-list")
        self.assertTrue(self.responses[-1][1]["requests"][0]["approved"])
        await self.send("enrollment-deny", request=str(pending.request_id), confirmed=True)
        self.assertEqual(self.responses[-1][1]["state"], "enrollment-denied")
        self.assertIsNone(self.auth.async_get_refresh_token(self.token.id))
        self.assertEqual(records.reviewable(include_approved=True), [])

    async def asyncSetUp(self):
        await guarded.GuardedLedgerTests.asyncSetUp(self)
        self.principal.close()
        self.auth = self.hass.auth = MultiAuth(self.user, self.token)
        self.principal = await authorization.AuthorizationTests.bind(self)
        self.sessions = GatewaySessions(self.host)
        self.host.retire_grants = self.sessions.retire
        self.client = GatewayClientConnection(self.sessions, self.principal)
        self.manager = GatewayManagement(self.sessions)
        self.browser_token = SimpleNamespace(
            id="browser-a",
            user=self.user,
            token_type="normal",
            expire_at=None,
            created_at=datetime.fromtimestamp(0, UTC),
            access_token_expiration=timedelta(seconds=1),
        )
        self.user.refresh_tokens[self.browser_token.id] = self.browser_token
        self.auth.tokens[self.browser_token.id] = self.browser_token
        self.responses = []
        self.browser = SimpleNamespace(
            hass=self.hass,
            user=self.user,
            refresh_token_id=self.browser_token.id,
            subscriptions={},
            send_result=lambda key, result: self.responses.append((key, result)),
            send_error=lambda key, code, message: self.responses.append((key, code, message)),
        )
        self.reviewer = await self.bind(
            self.hass, self.browser, self.owner, lambda owner: owner is self.owner
        )
        self.payload = json.dumps(
            {
                "version": 1,
                "kind": "mutation-request",
                "client": self.request.client,
                "challenge": self.request.challenge,
                "coordinator": self.request.coordinator,
                "history": self.request.history,
                "operationId": self.request.operation_id,
                "request": _document(self.request.request),
            }
        ).encode()
        self.stage = self.manager.stage(self.client, self.payload)
        self.hass.data = {STATE_KEY: self.manager}
        self.hass.is_stopping = False

    async def bind(self, hass, connection, owner, current):
        return await HaReviewer.bind(
            hass,
            connection,
            owner,
            current,
            listen=hass.bus.async_listen,
            now=lambda: self.clock,
        )

    async def asyncTearDown(self):
        self.release.set()
        self.worker_release.set()
        self.manager.close()
        self.reviewer.close()
        self.client.close()
        self.sessions.close()
        await guarded.GuardedLedgerTests.asyncTearDown(self)
        self.assertEqual(self.browser.subscriptions, {})

    async def review(self, reviewer=None):
        return await self.manager.review(
            reviewer or self.reviewer,
            self.stage,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
        )

    async def test_browser_can_compare_context_without_approving_or_suspending(self):
        original = self.manager.pending
        await self.send("context")
        result = self.responses[-1][1]
        self.assertEqual(result["state"], "context")
        self.assertEqual(result["context"]["origin"], self.identity.origin)
        self.assertEqual(result["context"]["history"], self.identity.history)
        self.assertEqual(result["context"]["registryRevision"], "0")
        self.assertIs(self.manager.pending, original)
        self.coordinator.capture_read(self.owner).check()
        self.assertEqual(self.sessions._sessions, {})

    async def test_admin_enrollment_list_exposes_only_proved_pending_metadata(self):
        from custom_components.vestahome.guided_enrollment import STATE_KEY as enrollment_key
        from custom_components.vestahome.guided_enrollment import PendingEnrollments
        from tests.test_guided_enrollment import payload

        records = self.hass.data[enrollment_key] = PendingEnrollments(lambda: 0)
        row = records.begin(payload())
        await self.send("enrollment-list")
        self.assertEqual(self.responses[-1][1], {"state": "enrollment-requests", "requests": []})
        proof = (
            f'{{"version":1,"operation":"{row.request.operation}",'
            f'"request":"{row.request_id}","signature":"c3ludGhldGlj"}}'
        ).encode()
        records.prove(proof, lambda *_: True)
        await self.send("enrollment-list")
        self.assertEqual(
            self.responses[-1][1],
            {
                "state": "enrollment-requests",
                "requests": [{"request": str(row.request_id), "label": "Synthetic computer"}],
            },
        )
        self.assertEqual(self.sessions._sessions, {})
        self.manager.computers = SimpleNamespace(snapshot={"revision": 4, "restore_pending": True})
        await self.send("enrollment-approve", request=str(row.request_id), confirmed=True)
        self.assertEqual(self.responses[-1][1], "unconfirmed")
        self.manager.computers.snapshot = {"revision": 4, "restore_pending": False}
        await self.send("enrollment-approve", request=str(row.request_id), confirmed=False)
        self.assertEqual(self.responses[-1][1], "unconfirmed")
        await self.send("enrollment-approve", request=str(row.request_id), confirmed=True)
        self.assertEqual(
            self.responses[-1][1],
            {"state": "enrollment-approved", "request": str(row.request_id)},
        )
        self.assertEqual(records.reviewable(), [])
        self.assertEqual(self.sessions._sessions, {})

    async def test_guided_standing_consent_only_applies_to_a_current_proved_request(self):
        from custom_components.vestahome.gateway_management_host import (
            capture_guided_standing_consent,
        )
        from custom_components.vestahome.guided_enrollment import STATE_KEY as enrollment_key
        from custom_components.vestahome.guided_enrollment import PendingEnrollments
        from tests.test_guided_enrollment import payload

        records = self.hass.data[enrollment_key] = PendingEnrollments(lambda: 0)
        row = records.begin(payload())
        proof = (
            f'{{"version":1,"operation":"{row.request.operation}",'
            f'"request":"{row.request_id}","signature":"c3ludGhldGlj"}}'
        ).encode()
        proved = records.prove(proof, lambda *_: True)
        approvals = []

        async def standing(_manager, policy):
            approvals.append(policy["revision"])
            return self.reviewer

        self.manager.computers = SimpleNamespace(
            snapshot={"revision": 4, "restore_pending": False, "auto_approve": False},
            standing_consent=standing,
        )
        await capture_guided_standing_consent(self.hass, records, proved)
        self.assertEqual(approvals, [])
        self.assertEqual(len(records.reviewable()), 1)

        self.manager.computers.snapshot = {
            "revision": 5,
            "restore_pending": False,
            "auto_approve": True,
            "auto_approval": {"user": self.reviewer.user_id, "token": self.reviewer.token_id},
        }

        async def replaced(manager, policy):
            self.hass.data[STATE_KEY] = GatewayManagement(self.sessions)
            return self.reviewer

        with patch.object(self.manager.computers, "standing_consent", replaced):
            await capture_guided_standing_consent(self.hass, records, proved)
        self.assertIsNone(proved.consent)
        self.hass.data[STATE_KEY] = self.manager
        await capture_guided_standing_consent(self.hass, records, proved)
        self.assertEqual(approvals, [5])
        approved = records.prove(proof, lambda *_: True)
        self.assertTrue(approved.consent.automatic)
        self.assertEqual(approved.consent.policy_revision, 5)
        self.assertEqual(self.sessions._sessions, {})

    async def test_browser_context_without_provider_is_fixed_unavailable(self):
        self.hass.data.pop(STATE_KEY)
        await self.send("context")
        self.assertEqual(self.responses[-1][1], "unavailable")

    async def send(self, action="status", **fields):
        await async_manage(
            self.hass,
            self.browser,
            {"id": 1, "type": COMMAND, "action": action, **fields},
            bind=self.bind,
        )
        return self.responses[-1]

    async def test_normal_browser_can_review_but_cannot_act_as_dedicated_client(self):
        self.reviewer.check_owner(self.owner)
        # Its refresh token predates renewed access tokens; creation age is not JWT age.
        with self.assertRaises(GatewayAuthorizationError):
            GatewayClientConnection(self.sessions, self.reviewer)
        with self.assertRaises(ApprovalError):
            self.manager.status(self.principal)
        self.assertNotIn("browser-a", repr(self.reviewer))

    async def test_long_lived_system_and_tokenless_connections_cannot_review(self):
        for token_type in ("long_lived_access_token", "system"):
            self.browser_token.token_type = token_type
            with self.assertRaises(GatewayAuthorizationError):
                await self.bind(self.hass, self.browser, self.owner, lambda owner: True)
        self.browser_token.token_type = "normal"
        self.browser.refresh_token_id = None
        with self.assertRaises(GatewayAuthorizationError):
            await self.bind(self.hass, self.browser, self.owner, lambda owner: True)
        self.browser.refresh_token_id = self.browser_token.id

    async def test_independent_two_step_review_commits_once_without_runtime_activation(self):
        status = await self.review()
        confirmation = status["pending"]["confirmation"]
        self.assertFalse(self.ledger.directory.exists())
        result = await self.manager.approve(self.reviewer, self.stage, confirmation)
        self.assertEqual(result, {"state": "committed", "pending": None})
        ledger = await self.execute(self.ledger.load)
        self.assertEqual(len(ledger.receipts), 1)
        self.assertEqual(ledger.receipts[0].token, self.principal.token_id)
        self.assertEqual(self.sessions._sessions, {})
        with self.assertRaises(ApprovalError):
            await self.manager.approve(self.reviewer, self.stage, confirmation)

    async def test_confirmation_cannot_be_transferred_to_another_browser_principal(self):
        state = await self.review()
        other = await self.bind(self.hass, self.browser, self.owner, lambda owner: True)
        try:
            self.assertIsNone(self.manager.status(other)["pending"]["confirmation"])
            with self.assertRaises(ApprovalError):
                await self.manager.approve(other, self.stage, state["pending"]["confirmation"])
        finally:
            other.close()

    async def test_wrong_permissions_and_unreviewed_or_replayed_confirmation_do_not_write(self):
        with self.assertRaises(ApprovalError):
            await self.manager.approve(self.reviewer, self.stage, "copied")
        with self.assertRaises(ApprovalError):
            await self.manager.review(
                self.reviewer,
                self.stage,
                scopes=frozenset({"content", "credential"}),
                boards=frozenset({"board-a"}),
            )
        self.assertFalse(self.ledger.directory.exists())
        await self.review()
        await self.manager.reject(self.reviewer, self.stage)
        self.assertFalse(self.ledger.directory.exists())

    async def test_reviewer_revocation_at_worker_boundary_denies_commit(self):
        confirmation = (await self.review())["pending"]["confirmation"]
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.manager.approve(self.reviewer, self.stage, confirmation))
        await self.entered.wait()
        self.auth.revoke_token(self.browser_token.id)
        self.release.set()
        with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
            await task
        self.assertEqual(self.manager.pending.state, "uncertain")
        with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
            await self.manager.reject(self.reviewer, self.stage)

    async def test_lost_reply_cancellation_retains_write_and_never_replays_approval(self):
        confirmation = (await self.review())["pending"]["confirmation"]
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.manager.approve(self.reviewer, self.stage, confirmation))
        await self.entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.host.busy)
        self.release.set()
        await self.host._pending
        self.assertEqual(self.manager.status(self.reviewer)["pending"]["state"], "uncertain")
        with self.assertRaises(ApprovalError):
            await self.manager.approve(self.reviewer, self.stage, confirmation)

    async def test_default_transport_status_is_unavailable_and_has_no_private_metadata(self):
        self.hass.data.clear()
        self.assertEqual(await self.send(), (1, {"state": "unavailable", "pending": None}))

    async def test_stopping_during_management_binding_releases_the_held_browser(self):
        async def stopping(*args):
            reviewer = await self.bind(*args)
            self.hass.is_stopping = True
            return reviewer

        before = self.browser.subscriptions.copy()
        await async_manage(
            self.hass, self.browser, {"id": 1, "type": COMMAND, "action": "status"}, bind=stopping
        )
        self.assertEqual(self.responses, [])
        self.assertEqual(self.manager.browsers, set())
        self.assertEqual(self.browser.subscriptions, before)

    async def test_transport_retains_one_browser_identity_for_review_and_approval(self):
        first = await self.send()
        self.assertEqual(first[1]["pending"]["id"], self.stage)
        reviewed = await self.send(
            "review", request=self.stage, scopes=["content"], boards=["board-a"]
        )
        self.assertEqual(reviewed[1]["pending"]["state"], "reviewed")
        result = await self.send(
            "approve", request=self.stage, confirmation=reviewed[1]["pending"]["confirmation"]
        )
        self.assertEqual(result[1]["state"], "committed")
        self.assertEqual(len(self.manager.browsers), 1)

    async def test_disconnect_notification_never_mutates_subscription_traversal(self):
        await self.send()
        for notification in self.browser.subscriptions.values():
            notification()
        self.browser.subscriptions.clear()
        await asyncio.sleep(0)
        self.assertEqual(self.browser.subscriptions, {})
        self.assertEqual(self.manager.browsers, set())

    async def test_invalid_transport_fields_and_duplicate_permissions_are_fixed_errors(self):
        result = await self.send(
            "review", request=self.stage, scopes=["content", "content"], boards=[]
        )
        self.assertEqual(result[1], "unconfirmed")
        result = await self.send(
            "approve", request=self.stage, confirmation="synthetic-private", extra="private"
        )
        self.assertEqual(result[1], "invalid_format")
        self.assertNotIn("private", str(self.responses))

    async def test_pair_review_has_no_timer_but_still_requires_current_client(self):
        with patch("time.monotonic", return_value=time.monotonic() + 86400):
            self.assertEqual(self.manager.status(self.reviewer)["pending"]["id"], self.stage)
        self.client.close()
        self.assertIsNone(self.manager.status(self.reviewer)["pending"])

    async def test_reviewer_revocation_after_sql_update_prevents_actual_commit(self):
        confirmation = (await self.review())["pending"]["confirmation"]
        original = self.ledger._write
        self.worker_release.clear()

        def update(connection, payload):
            original(connection, payload)
            self.pause()

        with (
            patch.object(self.ledger, "_write", update),
            patch.object(
                self.ledger, "_commit", side_effect=AssertionError("commit must not run")
            ) as commit,
        ):
            task = asyncio.create_task(
                self.manager.approve(self.reviewer, self.stage, confirmation)
            )
            await self.worker_wait()
            self.auth.revoke_token(self.browser_token.id)
            self.worker_release.set()
            with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
                await task
            commit.assert_not_called()

    async def test_late_reviewer_revocation_preserves_original_committed_receipt(self):
        confirmation = (await self.review())["pending"]["confirmation"]
        original = self.ledger._commit
        self.worker_release.clear()

        def commit(connection):
            original(connection)
            self.pause()

        with patch.object(self.ledger, "_commit", commit):
            task = asyncio.create_task(
                self.manager.approve(self.reviewer, self.stage, confirmation)
            )
            await self.worker_wait()
            self.auth.revoke_token(self.browser_token.id)
            self.worker_release.set()
            with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
                await task
        self.assertEqual(len((await self.execute(self.ledger.load)).receipts), 1)
        self.assertEqual(self.manager.pending.state, "uncertain")

    async def test_transport_never_sends_a_private_reply_after_browser_disconnect(self):
        reviewed = await self.send(
            "review", request=self.stage, scopes=["content"], boards=["board-a"]
        )
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(
            self.send(
                "approve", request=self.stage, confirmation=reviewed[1]["pending"]["confirmation"]
            )
        )
        await self.entered.wait()
        count = len(self.responses)
        for notification in self.browser.subscriptions.values():
            notification()
        self.browser.subscriptions.clear()
        self.release.set()
        await task
        self.assertEqual(len(self.responses), count)

    async def test_provider_replacement_retires_browsers_sessions_and_coordinator(self):
        await self.send()
        retire_management(self.hass)
        self.assertNotIn(STATE_KEY, self.hass.data)
        self.assertTrue(self.manager.closed)
        self.assertTrue(self.sessions._closed)
        self.assertEqual(
            self.browser.subscriptions, {self.reviewer._key: self.reviewer._notification}
        )
        with self.assertRaises(ApprovalError):
            self.coordinator.capture_read(self.owner)


class ManagementAdapterPolicyTests(unittest.TestCase):
    def test_admin_guard_precedes_async_response_and_setup_constructs_no_provider(self):
        root = Path(__file__).resolve().parents[1] / "custom_components/vestahome"
        adapter = ast.parse((root / "gateway_management_websocket.py").read_text(encoding="utf-8"))
        handler = next(node for node in adapter.body if isinstance(node, ast.AsyncFunctionDef))
        self.assertEqual(
            [
                ast.unparse(decorator.func if isinstance(decorator, ast.Call) else decorator)
                for decorator in handler.decorator_list
            ],
            [
                "websocket_api.websocket_command",
                "websocket_api.require_admin",
                "websocket_api.async_response",
            ],
        )
        setup = (root / "__init__.py").read_text(encoding="utf-8")
        adapter_source = (root / "gateway_management_websocket.py").read_text(encoding="utf-8")
        self.assertEqual(
            adapter_source.count("async_register_command(hass, websocket_gateway_management)"), 1
        )
        self.assertEqual(setup.count("setup_gateway_management(hass)"), 1)
        self.assertNotIn("GatewayManagement(", setup)
