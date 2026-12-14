"""Explicit checkpoint maintenance over isolated stores and synthetic browser principals."""

import asyncio
import json
import sqlite3
import time
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from custom_components.vestahome.computer_host import KEY, Computers
from custom_components.vestahome.connected_role_store import ConnectedRoleStore, open_role_rows
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_authorization import GatewayAuthorizationError
from custom_components.vestahome.gateway_client_host import _dispatch
from custom_components.vestahome.gateway_commit_checkpoint import CommitCheckpoint
from custom_components.vestahome.gateway_management import GatewayManagement
from custom_components.vestahome.gateway_management_host import COMMAND, async_manage
from custom_components.vestahome.gateway_sessions import GatewaySessions
from custom_components.vestahome.guided_enrollment import GUIDED_TOKEN_PREFIX
from tests import test_gateway_guarded_ledger as guarded
from tests import test_gateway_management as management


class CheckpointManagementTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = guarded.PollingWorkerLoop
    make_store = guarded.GuardedLedgerTests.make_store
    make_host = guarded.GuardedLedgerTests.make_host
    pause = guarded.GuardedLedgerTests.pause
    worker_wait = guarded.GuardedLedgerTests.worker_wait
    bind = management.ManagementTests.bind

    async def asyncSetUp(self):
        await management.ManagementTests.asyncSetUp(self)
        await self.manager.reject(self.reviewer, self.stage)
        self.maintenance = self.manager.checkpoint

    async def asyncTearDown(self):
        await management.ManagementTests.asyncTearDown(self)

    async def pair(self, *, lost=False):
        identity = self.manager.stage(self.client, self.payload)
        reviewed = await self.manager.review(
            self.reviewer, identity, scopes=frozenset({"content"}), boards=frozenset({"board-a"})
        )
        confirmation = reviewed["pending"]["confirmation"]
        original = self.ledger._commit

        def fail(connection):
            original(connection)
            raise sqlite3.OperationalError("synthetic-private")

        if lost:
            with patch.object(self.ledger, "_commit", fail), self.assertRaises(ApprovalError):
                await self.manager.approve(self.reviewer, identity, confirmation)
        else:
            await self.manager.approve(self.reviewer, identity, confirmation)

    async def inspect(self):
        return await self.maintenance.inspect(self.reviewer)

    def review(self, operation="activate"):
        return self.maintenance.capture(self.reviewer, operation)["checkpoint"]["confirmation"]

    async def confirm(self, operation="activate", confirmation=None):
        return await self.maintenance.confirm(
            self.reviewer, operation, confirmation or self.review(operation)
        )

    async def prepare_unpair(
        self, operation="operation-unpair", *, with_computers=True, disconnect=False
    ):
        if with_computers:
            store = ConnectedRoleStore(self.root / "roles.sqlite3")
            library = SimpleNamespace(
                connected_library=SimpleNamespace(authority=SimpleNamespace(store=store)),
                service=SimpleNamespace(_call=self.execute),
            )
            self.manager.computers = self.hass.data[KEY] = Computers(self.hass, library)
            await self.execute(store.read)
            await self.manager.computers.approved("client-a", self.principal)
        await self.coordinator.activate()
        ledger = await self.host.snapshot(self.principal)
        payload = json.loads(self.payload)
        payload["operationId"] = operation
        payload["request"].update(
            operation="unpair",
            epoch=str(ledger.approvals.rows[0].epoch),
            revision=str(ledger.approvals.revision),
        )
        if disconnect:
            with patch.object(Computers, "approve_guided", new_callable=AsyncMock) as guided:
                await _dispatch(self.manager, self.client, json.dumps(payload).encode())
                guided.assert_not_awaited()
            identity = self.manager.pending.identity
            self.client.close()
        else:
            identity = self.manager.stage(self.client, json.dumps(payload).encode())
        reviewed = await self.manager.review(
            self.reviewer, identity, scopes=frozenset({"content"}), boards=frozenset({"board-a"})
        )
        return identity, reviewed["pending"]["confirmation"]

    async def interrupt_unpair(self):
        await self.pair()
        identity, confirmation = await self.prepare_unpair()
        with patch.object(self.maintenance, "recover_unpair", side_effect=ApprovalError()):
            with self.assertRaises(ApprovalError):
                await self.manager.approve(self.reviewer, identity, confirmation)
        self.assertEqual(self.host.capture_record()[0].enrollment["kind"], "unpair")
        self.assertTrue(self.manager.computers.snapshot["computers"]["client-a"]["approved"])

    async def test_restart_recovers_unpair_without_replaying_ledger(self):
        await self.interrupt_unpair()
        computers = self.manager.computers
        await self.host.async_stop()
        self.manager.close()
        self.checkpoints = self.make_store(first_use=False)
        self.host = self.make_host()
        await self.host.read()
        self.sessions = GatewaySessions(self.host)
        self.host.retire_grants = self.sessions.retire
        self.manager = GatewayManagement(self.sessions)
        self.manager.computers = computers
        self.maintenance = self.manager.checkpoint
        await self.inspect()
        with self.assertRaises(ApprovalError):
            self.review("activate")
        with patch.object(self.ledger, "save", side_effect=AssertionError("must not replay")):
            await self.confirm("recover")
        self.assertFalse(computers.snapshot["computers"]["client-a"]["approved"])
        self.assertIsNone(self.host.capture_record()[0].enrollment)

    async def test_unpair_recovery_blocks_reapproval_after_review(self):
        await self.interrupt_unpair()
        await self.inspect()
        nonce = self.review("recover")
        computers = self.manager.computers
        await computers.approved("client-a", self.principal)
        with self.assertRaises(ApprovalError):
            await self.confirm("recover", nonce)
        self.assertTrue(computers.snapshot["computers"]["client-a"]["approved"])
        self.assertIsNotNone(self.host.capture_record()[0].enrollment)

    async def test_unpair_recovery_fences_reapproval_after_receipt_lookup(self):
        await self.interrupt_unpair()
        computers = self.manager.computers
        change = computers.change

        async def reapprove(revision, mutate, check):
            await self.execute(
                lambda: computers.store.change(
                    revision,
                    lambda value: value["computers"]["client-a"].update(approved=True),
                    lambda: None,
                )
            )
            await change(revision, mutate, check)

        await self.inspect()
        with patch.object(computers, "change", side_effect=reapprove):
            with self.assertRaisesRegex(LibraryError, "computer_change_unconfirmed"):
                await self.confirm("recover")
        self.assertTrue(computers.snapshot["computers"]["client-a"]["approved"])
        self.assertIsNotNone(self.host.capture_record()[0].enrollment)

    async def test_unpair_recovery_fences_checkpoint_change_before_policy_commit(self):
        await self.interrupt_unpair()
        computers = self.manager.computers
        change = computers.change

        async def replace_checkpoint(revision, mutate, check):
            await self.host.read()
            await change(revision, mutate, check)

        await self.inspect()
        with patch.object(computers, "change", side_effect=replace_checkpoint):
            with self.assertRaisesRegex(LibraryError, "computer_change_unconfirmed"):
                await self.confirm("recover")
        self.assertTrue(computers.snapshot["computers"]["client-a"]["approved"])

    async def test_unpair_recovery_fences_reviewer_revocation_before_policy_commit(self):
        await self.interrupt_unpair()
        computers = self.manager.computers
        change = computers.change

        async def revoke_reviewer(revision, mutate, check):
            self.reviewer.close()
            await change(revision, mutate, check)

        await self.inspect()
        with patch.object(computers, "change", side_effect=revoke_reviewer):
            with self.assertRaisesRegex(LibraryError, "computer_change_unconfirmed"):
                await self.confirm("recover")
        self.assertTrue(computers.snapshot["computers"]["client-a"]["approved"])

    async def test_unpair_recovery_after_lost_policy_ack_does_not_write_twice(self):
        await self.interrupt_unpair()
        computers = self.manager.computers

        @contextmanager
        def lose_ack(path, *args, **kwargs):
            with open_role_rows(path, *args, **kwargs) as connection:
                yield connection
            if path == computers.store.path and kwargs.get("write"):
                raise OSError("synthetic lost acknowledgement")

        await self.inspect()
        with patch("custom_components.vestahome.connected_role_store.open_role_rows", lose_ack):
            with self.assertRaisesRegex(LibraryError, "computer_change_unconfirmed"):
                await self.confirm("recover")
        retired = computers.snapshot["revision"]
        self.assertFalse(computers.snapshot["computers"]["client-a"]["approved"])
        await self.inspect()
        await self.confirm("recover")
        self.assertEqual(computers.snapshot["revision"], retired)
        self.assertIsNone(self.host.capture_record()[0].enrollment)

    async def test_unpair_recovery_selects_only_checkpoint_operation(self):
        await self.pair()
        identity, confirmation = await self.prepare_unpair("older-unpair", with_computers=False)
        await self.manager.approve(self.reviewer, identity, confirmation)
        await self.coordinator.activate()
        ledger = await self.host.snapshot(self.principal)
        payload = json.loads(self.payload)
        payload["operationId"] = "new-pair"
        payload["request"]["revision"] = str(ledger.approvals.revision)
        identity = self.manager.stage(self.client, json.dumps(payload).encode())
        reviewed = await self.manager.review(
            self.reviewer, identity, scopes=frozenset({"content"}), boards=frozenset({"board-a"})
        )
        await self.manager.approve(self.reviewer, identity, reviewed["pending"]["confirmation"])
        identity, confirmation = await self.prepare_unpair("reviewed-unpair")
        with patch.object(self.maintenance, "recover_unpair", side_effect=ApprovalError()):
            with self.assertRaises(ApprovalError):
                await self.manager.approve(self.reviewer, identity, confirmation)
        record, _ = self.host.capture_record()
        original = await self.host.enrollment_receipt(record)
        self.assertEqual(original.operation_id, "reviewed-unpair")
        await self.inspect()
        await self.confirm("recover")
        self.assertFalse(self.manager.computers.snapshot["computers"]["client-a"]["approved"])

    async def test_managed_pairing_reopens_the_settled_checkpoint_for_receipt_lookup(self):
        self.manager.activate_after_commit = self.coordinator.activate
        await self.pair()
        original = json.loads(self.payload)
        query = dict(
            version=1,
            kind="reconcile-request",
            coordinator=original["coordinator"],
            history=original["history"],
            client=original["request"]["client"],
            challenge=original["challenge"],
            operationId=original["operationId"],
        )
        result = json.loads(await _dispatch(self.manager, self.client, json.dumps(query).encode()))
        self.assertEqual(result["status"], "committed")
        self.assertEqual(result["result"]["state"], "approved")
        self.assertEqual(self.sessions._sessions, {})

    async def test_normal_unpair_completes_both_participants(self):
        await self.pair()
        identity, confirmation = await self.prepare_unpair()
        await self.manager.approve(self.reviewer, identity, confirmation)
        self.assertFalse(self.manager.computers.snapshot["computers"]["client-a"]["approved"])
        self.assertIsNone(self.host.capture_record()[0].enrollment)

    async def test_unpair_receipt_is_available_while_connected_grants_stay_suspended(self):
        await self.pair()
        identity, confirmation = await self.prepare_unpair()
        original = self.manager.pending.submission
        query = {
            "version": 1,
            "kind": "reconcile-request",
            "coordinator": original.coordinator,
            "history": original.history,
            "client": original.client,
            "challenge": original.challenge,
            "operationId": original.operation_id,
        }
        watch = json.dumps(dict(query, kind="reconcile-watch")).encode()
        closed = asyncio.Event()
        abandoned = asyncio.create_task(_dispatch(self.manager, self.client, watch, closed=closed))
        await asyncio.sleep(0)
        closed.set()
        with self.assertRaises(ApprovalError):
            await asyncio.wait_for(abandoned, 1)
        watcher = asyncio.create_task(
            _dispatch(self.manager, self.client, watch, closed=asyncio.Event())
        )
        try:
            await asyncio.sleep(0)
            self.assertFalse(watcher.done())
            await self.manager.approve(self.reviewer, identity, confirmation)
            result = json.loads(await asyncio.wait_for(watcher, 1))
            self.assertEqual(result["status"], "committed")
        finally:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
        result = json.loads(await _dispatch(self.manager, self.client, json.dumps(query).encode()))
        self.assertEqual(result["status"], "committed")
        self.assertEqual(result["result"]["state"], "unpaired")
        query["operationId"] = "other-operation"
        with self.assertRaises(ApprovalError):
            await _dispatch(self.manager, self.client, json.dumps(query).encode())
        self.assertIsNone(self.coordinator._active)
        self.assertEqual(self.sessions._sessions, {})

    async def test_repeat_pair_recovery_only_restores_review_until_admin_approval(self):
        self.manager.activate_after_commit = self.coordinator.activate
        await self.pair()
        identity, confirmation = await self.prepare_unpair()
        await self.manager.approve(self.reviewer, identity, confirmation)
        ledger = await self.host.snapshot(self.principal)
        # Role access may already display Approved independently of the pairing ledger.
        await self.manager.computers.approved("client-a", self.principal)
        original = json.loads(self.payload)
        original.update(kind="recover-pair-review", operationId="repeat-pair")
        original["request"].update(revision=str(ledger.approvals.revision), boards=[])

        async def recover(value):
            return await _dispatch(self.manager, self.client, json.dumps(value).encode())

        for invalid in (
            dict(original, history="wrong-history"),
            dict(original, operationId="operation-unpair"),
            dict(original, request=dict(original["request"], revision="0")),
            dict(
                original,
                client="other-computer",
                request=dict(original["request"], client="other-computer"),
            ),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ApprovalError):
                await recover(invalid)
            self.assertIsNone(self.manager.pending)

        saved = self.ledger.path.read_bytes()
        self.token.client_name = GUIDED_TOKEN_PREFIX + "synthetic"
        response = json.loads(await recover(dict(original, kind="mutation-request")))
        self.assertEqual(response["code"], "uncertain")
        pending = self.manager.pending
        await recover(original)
        self.assertIs(self.manager.pending, pending)
        self.assertEqual(self.ledger.path.read_bytes(), saved)
        reviewed = await self.manager.review(
            self.reviewer, pending.identity, scopes=frozenset({"content"}), boards=frozenset()
        )
        watch = json.dumps(
            dict(
                version=1,
                kind="reconcile-watch",
                coordinator=original["coordinator"],
                history=original["history"],
                client=original["client"],
                challenge=original["challenge"],
                operationId=original["operationId"],
            )
        ).encode()
        watcher = asyncio.create_task(
            _dispatch(self.manager, self.client, watch, closed=asyncio.Event())
        )
        try:
            await asyncio.sleep(0)
            self.assertFalse(watcher.done())
            await self.manager.approve(
                self.reviewer, pending.identity, reviewed["pending"]["confirmation"]
            )
            self.assertEqual(json.loads(await asyncio.wait_for(watcher, 1))["status"], "committed")
        finally:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
        settled = await self.host.snapshot(self.principal)
        self.assertEqual(settled.approvals.rows[0].client, "client-a")
        self.assertEqual(settled.approvals.revision, ledger.approvals.revision + 1)
        self.assertEqual(self.sessions._sessions, {})
        with self.assertRaises(ApprovalError):
            await recover(original)

    async def test_unpair_can_be_reviewed_and_committed_after_client_disconnect(self):
        await self.pair()
        notices = []
        self.manager.notify_unpair = notices.append
        identity, confirmation = await self.prepare_unpair(disconnect=True)
        self.assertEqual(notices, [True])
        with patch("time.monotonic", return_value=time.monotonic() + 86400):
            self.assertEqual(self.manager.status(self.reviewer)["pending"]["id"], identity)
        await self.manager.approve(self.reviewer, identity, confirmation)
        self.assertEqual(notices, [True, False])
        self.assertFalse(self.manager.computers.snapshot["computers"]["client-a"]["approved"])
        self.assertIsNone(self.host.capture_record()[0].enrollment)
        self.assertEqual(len(self.auth.by_token[self.principal.token_id]), 0)

    async def test_disconnected_unpair_cannot_commit_after_original_token_revocation(self):
        await self.pair()
        identity, confirmation = await self.prepare_unpair(disconnect=True)
        self.auth.revoke_token(self.principal.token_id)
        with self.assertRaises(GatewayAuthorizationError):
            await self.manager.approve(self.reviewer, identity, confirmation)
        self.assertTrue(self.manager.computers.snapshot["computers"]["client-a"]["approved"])
        self.assertIsNone(self.manager.status(self.reviewer)["pending"])

    async def test_lost_unpair_review_can_be_restored_and_cannot_replay_commit(self):
        await self.pair()
        await self.prepare_unpair()
        pending = self.manager.pending
        submission = pending.submission
        original = json.loads(self.payload)
        original.update(kind="recover-unpair-review", operationId=submission.operation_id)
        original["request"].update(
            operation="unpair", epoch=submission.request.epoch, revision=submission.request.revision
        )
        recovery = json.dumps(original).encode()
        self.manager._discard()
        await _dispatch(self.manager, self.client, recovery)
        restored = self.manager.pending
        await _dispatch(self.manager, self.client, recovery)
        self.assertIs(self.manager.pending, restored)
        self.assertEqual(restored.state, "requested")
        self.assertTrue(self.manager.computers.snapshot["computers"]["client-a"]["approved"])
        reviewed = await self.manager.review(
            self.reviewer,
            restored.identity,
            scopes=frozenset({"content"}),
            boards=frozenset({"board-a"}),
        )
        await self.manager.approve(
            self.reviewer, restored.identity, reviewed["pending"]["confirmation"]
        )
        with self.assertRaises(ApprovalError):
            await _dispatch(self.manager, self.client, recovery)
        self.assertIsNone(self.manager.pending)

    async def test_inspection_explicitly_retires_admission_and_creates_no_approval(self):
        before = self.checkpoints.path.read_bytes()
        result = await self.inspect()
        self.assertEqual(result["checkpoint"]["phase"], "inspected")
        self.assertIsNone(self.coordinator._active)
        self.assertEqual(self.sessions._sessions, {})
        self.assertEqual(self.checkpoints.path.read_bytes(), before)
        self.assertFalse(self.ledger.directory.exists())

    async def test_activation_requires_separate_exact_review_and_never_resumes_clients(self):
        await self.pair()
        before = self.ledger.path.read_bytes()
        await self.inspect()
        with self.assertRaises(ApprovalError):
            await self.maintenance.confirm(self.reviewer, "activate", "made-up")
        result = await self.confirm()
        self.assertEqual(result["checkpoint"]["phase"], "active")
        self.coordinator.capture_read(self.owner).check()
        self.assertEqual(self.sessions._sessions, {})
        self.assertEqual(self.ledger.path.read_bytes(), before)
        with self.assertRaises(GatewayAuthorizationError):
            self.sessions.admit(self.principal, "client-a", "content")

    async def test_successor_recovery_closes_only_matching_uncertain_marker_without_replay(self):
        await self.pair(lost=True)
        pending = self.manager.pending
        inspected = await self.inspect()
        self.assertIsNotNone(inspected["checkpoint"]["pendingDigest"])
        with self.assertRaises(ApprovalError):
            self.review("activate")
        with patch.object(self.ledger, "save", side_effect=AssertionError("must not replay")):
            result = await self.confirm("recover")
        self.assertEqual(result["checkpoint"]["phase"], "recovered")
        self.assertIsNone(self.manager.pending)
        self.assertIsNone(self.coordinator._active)
        ledger = await self.execute(self.ledger.load)
        self.assertEqual(len(ledger.receipts), 1)
        self.assertEqual(ledger.receipts[0].operation_id, pending.submission.operation_id)
        await self.inspect()
        await self.confirm()
        self.assertEqual(self.sessions._sessions, {})

    async def test_automatic_approval_lost_ack_recovers_missing_enrollment_without_replay(self):
        identity = self.manager.stage(self.client, self.payload)
        pending = self.manager.pending
        original = self.ledger._commit

        def fail(connection):
            original(connection)
            raise sqlite3.OperationalError("synthetic-private")

        computers = SimpleNamespace(
            hass=self.hass,
            snapshot={"restore_pending": False, "computers": {}},
            approved=AsyncMock(),
        )
        self.manager.computers = computers
        try:
            with patch.object(self.ledger, "_commit", fail), self.assertRaises(ApprovalError):
                await Computers._commit_initial(
                    computers, self.manager, identity, pending, self.reviewer
                )
            computers.approved.assert_not_awaited()
            await self.inspect()
            with (
                patch(
                    "custom_components.vestahome.gateway_principal.time.time",
                    return_value=self.clock,
                ),
                patch.object(self.ledger, "save", side_effect=AssertionError("must not replay")),
            ):
                await self.confirm("recover")
            self.assertIsNone(self.manager.pending)
            self.assertEqual(computers.approved.await_count, 1)
            binding = computers.approved.await_args.args[1]
            self.assertEqual(
                (binding.user_id, binding.token_id),
                (self.principal.user_id, self.principal.token_id),
            )
        finally:
            self.manager.computers = None

    async def test_prepared_old_hash_is_blocked_not_blessed_or_replayed(self):
        identity = self.manager.stage(self.client, self.payload)
        reviewed = await self.manager.review(
            self.reviewer, identity, scopes=frozenset({"content"}), boards=frozenset({"board-a"})
        )
        with (
            patch.object(self.checkpoints, "settle", side_effect=ApprovalError()),
            self.assertRaises(ApprovalError),
        ):
            await self.manager.approve(self.reviewer, identity, reviewed["pending"]["confirmation"])
        await self.inspect()
        with (
            patch.object(self.ledger, "save", side_effect=AssertionError("must not replay")),
            self.assertRaises(ApprovalError),
        ):
            await self.confirm("recover")
        self.assertEqual(self.manager.pending.state, "uncertain")
        self.assertIsNone(self.coordinator._active)
        self.assertIsNotNone((await self.host.read()).pending)

    async def test_restart_recovers_exact_pair_receipt_and_durable_enrollment(self):
        identity = self.manager.stage(self.client, self.payload)
        pending = self.manager.pending
        computers = SimpleNamespace(
            hass=self.hass,
            snapshot={"restore_pending": False, "computers": {}},
            approved=AsyncMock(side_effect=ApprovalError()),
        )
        self.manager.computers = computers
        with self.assertRaises(ApprovalError):
            await Computers._commit_initial(
                computers, self.manager, identity, pending, self.reviewer
            )
        await self.host.async_stop()
        self.manager.close()
        self.checkpoints = self.make_store(first_use=False)
        self.host = self.make_host()
        record = await self.host.read()
        self.assertEqual(record.enrollment["operation"], pending.submission.operation_id)
        self.sessions = GatewaySessions(self.host)
        self.host.retire_grants = self.sessions.retire
        self.manager = GatewayManagement(self.sessions)
        self.manager.computers = computers
        self.maintenance = self.manager.checkpoint
        computers.approved.reset_mock(side_effect=True)
        await self.inspect()
        with self.assertRaises(ApprovalError):
            self.review("activate")
        token = self.auth.tokens.pop(self.principal.token_id)
        try:
            with self.assertRaises(GatewayAuthorizationError):
                await self.confirm("recover")
            computers.approved.assert_not_awaited()
            self.assertEqual(self.host.capture_record()[0].enrollment, record.enrollment)
        finally:
            self.auth.tokens[token.id] = token
        await self.inspect()
        with (
            patch(
                "custom_components.vestahome.gateway_principal.time.time", return_value=self.clock
            ),
            patch.object(self.ledger, "save", side_effect=AssertionError("must not replay")),
        ):
            await self.confirm("recover")
        computers.approved.assert_awaited_once()
        self.assertIsNone(self.host.capture_record()[0].enrollment)

    async def test_another_browser_cannot_use_confirmation_and_expiry_does_not_replay(self):
        await self.inspect()
        nonce = self.review()
        other = await self.bind(
            self.hass, self.browser, self.owner, lambda owner: owner is self.owner
        )
        try:
            self.assertIsNone(self.maintenance.status(other)["checkpoint"]["confirmation"])
            with self.assertRaises(ApprovalError):
                await self.maintenance.confirm(other, "activate", nonce)
            with (
                patch(
                    "custom_components.vestahome.gateway_checkpoint_management.time.monotonic",
                    return_value=float("inf"),
                ),
                self.assertRaises(ApprovalError),
            ):
                await self.maintenance.confirm(self.reviewer, "activate", nonce)
        finally:
            other.close()
        self.assertIsNone(self.coordinator._active)

    async def test_changed_host_or_coordinator_generation_invalidates_confirmation(self):
        for change in (self.host.read, self.coordinator.activate):
            await self.inspect()
            nonce = self.review()
            await change()
            with self.assertRaises(ApprovalError):
                await self.maintenance.confirm(self.reviewer, "activate", nonce)

    async def test_pairing_and_checkpoint_review_do_not_interleave(self):
        identity = self.manager.stage(self.client, self.payload)
        with self.assertRaises(ApprovalError):
            await self.inspect()
        await self.manager.reject(self.reviewer, identity)
        await self.inspect()
        self.review()
        with self.assertRaises(ApprovalError):
            self.manager.stage(self.client, self.payload)

    async def test_cancellation_during_activation_keeps_admission_retired(self):
        await self.inspect()
        nonce = self.review()
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.maintenance.confirm(self.reviewer, "activate", nonce))
        await self.entered.wait()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.release.set()
        await self.coordinator.async_stop()
        self.assertIsNone(self.coordinator._active)
        self.assertIsNone(self.maintenance.review)

    async def test_reviewer_revocation_at_checkpoint_precommit_prevents_settlement(self):
        await self.pair(lost=True)
        await self.inspect()
        nonce = self.review("recover")
        original = self.checkpoints._write

        def pause(connection, payload):
            original(connection, payload)
            self.pause()

        self.worker_release.clear()
        with (
            patch.object(self.checkpoints, "_write", pause),
            patch.object(self.checkpoints, "_commit") as commit,
        ):
            task = asyncio.create_task(self.maintenance.confirm(self.reviewer, "recover", nonce))
            await self.worker_wait()
            self.auth.revoke_token(self.browser_token.id)
            self.worker_release.set()
            with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
                await task
            commit.assert_not_called()
        self.assertIsNotNone((await self.host.read()).pending)
        self.assertEqual(self.manager.pending.state, "uncertain")

    async def test_invalid_fields_and_no_provider_never_initialize(self):
        for action, fields in (
            ("checkpoint-inspect", {"extra": "private"}),
            ("checkpoint-review", {"operation": "seed", "digest": "private"}),
        ):
            await async_manage(
                self.hass,
                self.browser,
                {"id": 1, "type": COMMAND, "action": action, **fields},
                bind=self.bind,
            )
            self.assertEqual(self.responses[-1][1], "invalid_format")
            self.assertNotIn("private", str(self.responses[-1]))
        self.hass.data.clear()
        await async_manage(
            self.hass,
            self.browser,
            {"id": 1, "type": COMMAND, "action": "checkpoint-inspect"},
            bind=self.bind,
        )
        self.assertEqual(self.responses[-1][1], "unavailable")
        self.assertFalse(self.ledger.directory.exists())

    async def test_unseeded_metadata_offers_no_first_use_or_recovery(self):
        await self.inspect()
        record = CommitCheckpoint(self.identity.origin, self.identity.coordinator)
        self.host._record = self.maintenance.record = record
        before = self.checkpoints.path.read_bytes()
        self.assertIsNone(self.maintenance.status(self.reviewer)["checkpoint"]["digest"])
        for operation in ("seed", "recover", "activate"):
            with self.assertRaises(ApprovalError):
                self.review(operation)
        self.assertEqual(before, self.checkpoints.path.read_bytes())
        self.assertFalse(self.ledger.directory.exists())

    async def test_late_revocation_keeps_settlement_but_not_success_or_marker_resolution(self):
        await self.pair(lost=True)
        await self.inspect()
        nonce = self.review("recover")
        original = self.checkpoints._commit

        def lost(connection):
            original(connection)
            self.pause()

        self.worker_release.clear()
        with patch.object(self.checkpoints, "_commit", lost):
            task = asyncio.create_task(self.maintenance.confirm(self.reviewer, "recover", nonce))
            await self.worker_wait()
            self.auth.revoke_token(self.browser_token.id)
            self.worker_release.set()
            with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
                await task
        self.assertIsNone((await self.host.read()).pending)
        self.assertEqual(self.manager.pending.state, "uncertain")
        self.assertIsNone(self.coordinator._active)

    async def test_provider_close_during_activation_cannot_publish_authority(self):
        await self.inspect()
        nonce = self.review()
        self.entered.clear()
        self.release.clear()
        task = asyncio.create_task(self.maintenance.confirm(self.reviewer, "activate", nonce))
        await self.entered.wait()
        self.manager.close()
        self.release.set()
        with self.assertRaises((ApprovalError, GatewayAuthorizationError)):
            await task
        self.assertIsNone(self.coordinator._active)
        self.assertEqual(self.sessions._sessions, {})
