"""Synthetic first-contact enrollment admission. No HA instance or credentials."""

import asyncio
import base64
import json
import sqlite3
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from custom_components.vestahome.guided_enrollment import (
    MAX_PENDING,
    PENDING_SECONDS,
    RETAIN_SECONDS,
    EnrollmentConsent,
    EnrollmentRequestError,
    PendingEnrollments,
)
from custom_components.vestahome.guided_enrollment_store import EnrollmentStore
from tests.test_gateway_guarded_ledger import PollingWorkerLoop


def payload(operation=None, **changes):
    request = {
        "version": 1,
        "operation": str(operation or uuid.uuid4()),
        "label": "Synthetic computer",
        "client_key": base64.urlsafe_b64encode(bytes(range(32))).rstrip(b"=").decode(),
    }
    request.update(changes)
    return json.dumps(request).encode()


class PairNotificationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name) / "private" / "enrollment.sqlite3"
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))

    def store(self):
        return EnrollmentStore(self.database, self.worker)

    async def worker(self, call, *args):
        future = self.pool.submit(call, *args)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def test_approval_and_delivery_binding_survive_restart_without_renewing_or_issuing(self):
        records = PendingEnrollments(lambda: 0, store=self.store())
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
        consent = EnrollmentConsent("admin", "browser-token", 7)
        approved = records.approve(str(pending.request_id), consent)
        await records.flush()
        restarted = PendingEnrollments(lambda: 9999999, store=self.store())
        await restarted.restore()
        restored = restarted.prove(proof, lambda *_: True)
        self.assertEqual(restored.consent, consent)
        self.assertIsNone(restored.expires)
        self.assertIsNone(restored.delivered_token)
        binding = "a" * 64
        self.assertEqual((await restarted.reserve_delivery(restored, binding)).state, "reserved")
        self.assertEqual((await self.store().async_reserve(restored, binding)).state, "uncertain")
        await restarted.commit_delivery(restored, binding, b"synthetic sealed", "issued-token-id")
        recovered = PendingEnrollments(lambda: 19999999, store=self.store())
        await recovered.restore()
        original = recovered.pairing_delivery(
            pending.request.operation.hex, pending.request_id.hex, "issued-token-id", "admin"
        )
        self.assertIsNotNone(original)
        self.assertEqual(original.consent, approved.consent)
        delivery = await recovered.reserve_delivery(original, binding)
        self.assertEqual(delivery.state, "issued")
        self.assertEqual(delivery.token_id, "issued-token-id")
        self.assertEqual(delivery.envelope, b"synthetic sealed")
        self.assertEqual((await recovered.reserve_delivery(original, "b" * 64)).state, "conflict")
        recovered.deny(str(pending.request_id))
        await recovered.flush()
        after_cancel = PendingEnrollments(lambda: 29999999, store=self.store())
        await after_cancel.restore()
        self.assertEqual(after_cancel.reviewable(include_approved=True), [])
        self.assertIsNone(
            after_cancel.pairing_delivery(
                pending.request.operation.hex, pending.request_id.hex, "issued-token-id", "admin"
            )
        )

    async def test_decision_wakes_only_claims_for_that_request(self):
        records = PendingEnrollments(lambda: 0)

        def prove():
            pending = records.begin(payload())
            proof = json.dumps(
                {
                    "version": 1,
                    "operation": str(pending.request.operation),
                    "request": str(pending.request_id),
                    "signature": "c3ludGhldGlj",
                }
            ).encode()
            return records.prove(proof, lambda *_: True)

        first, second = prove(), prove()
        async with asyncio.TaskGroup() as tasks:
            approved = tasks.create_task(records.wait_for_decision(first, timeout=60))
            denied = tasks.create_task(records.wait_for_decision(second, timeout=60))
            await asyncio.sleep(0)
            self.assertFalse(approved.done())
            self.assertFalse(denied.done())
            records.approve(str(first.request_id), EnrollmentConsent("admin", "browser-token", 1))
            async with asyncio.timeout(1):
                await approved
            self.assertFalse(denied.done())
            records.deny(str(second.request_id))
            async with asyncio.timeout(1):
                await denied

    async def test_pending_pair_and_notification_return_after_restart(self):
        notices = []
        records = PendingEnrollments(lambda: 0, store=self.store(), notify=notices.append)
        original = records.begin(payload())
        await records.flush()
        self.assertEqual(notices, [])
        proof = json.dumps(
            {
                "version": 1,
                "operation": str(original.request.operation),
                "request": str(original.request_id),
                "signature": "c3ludGhldGlj",
            }
        ).encode()
        records.prove(proof, lambda *_: True)
        await records.flush()
        await records.flush()
        self.assertEqual(notices, [True])

        restarted = PendingEnrollments(lambda: 99999, store=self.store(), notify=notices.append)
        await restarted.restore()
        self.assertEqual(restarted.reviewable(), records.reviewable())
        self.assertEqual(notices, [True, True])
        restarted.deny(str(original.request_id))
        await restarted.flush()
        self.assertEqual(await self.store().async_load(), {})
        self.assertEqual(notices, [True, True, False])

    async def test_stale_writer_cannot_recreate_or_settle_a_denied_request(self):
        records = PendingEnrollments(lambda: 0, store=self.store())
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
        consent = EnrollmentConsent("admin", "browser-token", 7)
        approved = records.approve(str(pending.request_id), consent)
        binding = "a" * 64
        await records.reserve_delivery(approved, binding)

        restarted = PendingEnrollments(lambda: 10, store=self.store())
        await restarted.restore()
        restarted.deny(str(pending.request_id))
        await restarted.flush()
        with self.assertRaises(OSError):
            await records.commit_delivery(approved, binding, b"synthetic sealed", "issued-id")

        second = PendingEnrollments(lambda: 20, store=self.store())
        await second.restore()
        replacement = second.begin(payload(pending.request.operation))
        self.assertNotEqual(replacement.request_id, pending.request_id)
        new_proof = proof.replace(
            str(pending.request_id).encode(), str(replacement.request_id).encode()
        )
        second.prove(new_proof, lambda *_: True)
        replacement = second.approve(str(replacement.request_id), consent)
        self.assertEqual((await second.reserve_delivery(replacement, binding)).state, "conflict")

    async def test_store_rejects_modified_schema_without_recreating_it(self):
        self.assertEqual(await self.store().async_load(), {})

        def alter_schema():
            with closing(sqlite3.connect(self.database)) as connection, connection:
                connection.execute("ALTER TABLE enrollment_delivery ADD COLUMN unexpected TEXT")
            return self.database.read_bytes()

        altered = await self.worker(alter_schema)
        with self.assertRaisesRegex(OSError, "Guided enrollment storage unavailable"):
            await self.store().async_load()
        self.assertEqual(await self.worker(self.database.read_bytes), altered)


class PendingEnrollmentTests(unittest.TestCase):
    def test_optional_version_is_display_metadata_bound_to_the_exact_request(self):
        records = PendingEnrollments(lambda: 0)
        operation = uuid.uuid4()
        first = records.begin(payload(operation, app_version="1.2.3"))
        self.assertEqual(first.request.app_version, "1.2.3")
        self.assertIs(records.begin(payload(operation, app_version="1.2.3")), first)
        with self.assertRaisesRegex(EnrollmentRequestError, "enrollment_operation_conflict"):
            records.begin(payload(operation, app_version="1.2.4"))
        for bad in (None, True, "", "<unsafe>", "1." + "2" * 100):
            with self.assertRaisesRegex(EnrollmentRequestError, "invalid_enrollment_request"):
                records.begin(payload(app_version=bad))

    def test_display_profile_is_optional_bounded_and_bound_to_the_original_request(self):
        records = PendingEnrollments(lambda: 0)
        operation = uuid.uuid4()
        profile = dict(name="Alex", accent="#F59E0B", preview="Realistic")
        first = records.begin(payload(operation, profile=profile))
        self.assertEqual(first.request.profile, ("Alex", "#F59E0B", "Realistic"))
        self.assertIs(records.begin(payload(operation, profile=profile)), first)
        with self.assertRaisesRegex(EnrollmentRequestError, "enrollment_operation_conflict"):
            records.begin(payload(operation, profile=profile | {"name": "Another"}))
        for bad in (None, {}, profile | {"role": "Admin"}, profile | {"accent": "red"}):
            with self.assertRaisesRegex(EnrollmentRequestError, "invalid_enrollment_request"):
                records.begin(payload(profile=bad))

    def test_retry_preserves_exact_request_and_rejects_changes_or_expiry(self):
        now = 0.0
        records = PendingEnrollments(lambda: now)
        operation = uuid.uuid4()
        first = records.begin(payload(operation))
        now += 1
        self.assertIs(records.begin(payload(operation)), first)
        with self.assertRaisesRegex(EnrollmentRequestError, "^enrollment_operation_conflict$"):
            records.begin(payload(operation, label="Changed"))
        now = PENDING_SECONDS
        with self.assertRaisesRegex(EnrollmentRequestError, "^enrollment_expired$"):
            records.begin(payload(operation))

    def test_invalid_fields_and_duplicate_fields_do_not_consume_capacity(self):
        records = PendingEnrollments(lambda: 0)
        duplicate = payload().replace(b'"version": 1', b'"version": 1, "version": 1')
        for invalid in (
            duplicate,
            payload(version=True),
            payload(label="Bad\nlabel"),
            payload(client_key="a" * 44 + "="),
            payload(approved=True),
            b" " * 2049,
        ):
            with self.assertRaisesRegex(EnrollmentRequestError, "^invalid_enrollment_request$"):
                records.begin(invalid)
        for _ in range(MAX_PENDING):
            records.begin(payload())
        with self.assertRaisesRegex(EnrollmentRequestError, "^enrollment_capacity$"):
            records.begin(payload())

    def test_expired_tombstones_free_capacity_without_reusing_request_identity(self):
        now = 0.0
        records = PendingEnrollments(lambda: now)
        operation = uuid.uuid4()
        first = records.begin(payload(operation))
        for _ in range(MAX_PENDING - 1):
            records.begin(payload())
        now = PENDING_SECONDS
        with self.assertRaisesRegex(EnrollmentRequestError, "^enrollment_capacity$"):
            records.begin(payload())
        now += RETAIN_SECONDS
        self.assertNotEqual(records.begin(payload(operation)).request_id, first.request_id)

    def test_proof_requires_exact_live_request_and_is_idempotent(self):
        now = 0.0
        records = PendingEnrollments(lambda: now)
        operation = uuid.uuid4()
        first = records.begin(payload(operation))
        signed = {
            "version": 1,
            "operation": str(operation),
            "request": str(first.request_id),
            "signature": "c3ludGhldGlj",
        }
        document = json.dumps(signed).encode()
        with self.assertRaisesRegex(EnrollmentRequestError, "^invalid_enrollment_proof$"):
            records.prove(document, lambda *_: False)

        def verify(key, transcript, signature):
            self.assertEqual(key, bytes(range(32)))
            self.assertIn(str(first.request_id).encode(), transcript)
            self.assertEqual(signature, b"synthetic")
            return True

        self.assertEqual(records.reviewable(), [])
        proved = records.prove(document, verify)
        self.assertEqual(
            records.reviewable(),
            [{"request": str(first.request_id), "label": "Synthetic computer"}],
        )
        self.assertTrue(proved.proved)
        self.assertIs(records.prove(document, verify), proved)
        self.assertEqual(records.begin(payload(operation)).request_id, first.request_id)
        now = 30 * 24 * 60 * 60
        self.assertIs(records.prove(document, verify), proved)
        self.assertEqual(records.reviewable()[0]["request"], str(first.request_id))
        self.assertIs(records.begin(payload(operation)), proved)
        consent = EnrollmentConsent("admin", "browser-token", 1)
        self.assertIs(records.approve(str(first.request_id), consent).consent, consent)
        self.assertEqual(records.reviewable(), [])

    def test_proved_request_can_be_denied_after_a_long_wait(self):
        now = 0.0
        records = PendingEnrollments(lambda: now)
        operation = uuid.uuid4()
        first = records.begin(payload(operation))
        proof = json.dumps(
            dict(
                version=1,
                operation=str(operation),
                request=str(first.request_id),
                signature="c3ludGhldGlj",
            )
        ).encode()
        records.prove(proof, lambda *_: True)
        now = 30 * 24 * 60 * 60
        denied = records.deny(str(first.request_id))
        self.assertIs(records.deny(str(first.request_id)), denied)
        self.assertEqual(records.reviewable(), [])
        with self.assertRaisesRegex(EnrollmentRequestError, "^enrollment_denied$"):
            records.begin(payload(operation))
        with self.assertRaisesRegex(EnrollmentRequestError, "^enrollment_denied$"):
            records.prove(proof, lambda *_: True)
        claim = json.loads(proof)
        claim["delivery_key"] = "A" * 43
        with self.assertRaisesRegex(EnrollmentRequestError, "^enrollment_denied$"):
            records.delivery_request(json.dumps(claim).encode())
        with self.assertRaises(EnrollmentRequestError):
            records.approve(str(first.request_id), EnrollmentConsent("admin", "browser-token", 1))

    def test_delivery_consent_binds_initial_pair_to_operation_computer_token_and_user(self):
        now = 0.0
        records = PendingEnrollments(lambda: now)
        operation = uuid.uuid4()
        pending = records.begin(payload(operation))
        document = json.dumps(
            dict(
                version=1,
                operation=str(operation),
                request=str(pending.request_id),
                signature="c3ludGhldGlj",
            )
        ).encode()
        records.prove(document, lambda *_: True)
        consent = EnrollmentConsent("admin", "browser-token", 1)
        approved = records.approve(str(pending.request_id), consent)
        args = (operation.hex, pending.request_id.hex, "issued-token", "admin")
        self.assertIsNone(records.pairing_delivery(*args))
        records.record_delivery(approved, "issued-token")
        self.assertIs(records.pairing_delivery(*args).consent, consent)
        for index in range(len(args)):
            modified = list(args)
            modified[index] = uuid.uuid4().hex
            self.assertIsNone(records.pairing_delivery(*modified))
        now = 30 * 24 * 60 * 60
        delivered = records.pairing_delivery(*args)
        self.assertIsNotNone(delivered)
        records.complete_pairing(delivered)
        self.assertIsNone(records.pairing_delivery(*args))
        self.assertEqual(records.reviewable(include_approved=True), [])

    def test_approved_request_survives_arbitrary_delay_and_can_be_explicitly_cancelled(self):
        now = 0
        records = PendingEnrollments(lambda: now)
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
        consent = EnrollmentConsent("admin", "browser-token", 1)
        approved = records.approve(str(pending.request_id), consent)
        self.assertIsNone(approved.expires)
        now = 365 * 24 * 60 * 60
        self.assertTrue(records.current(approved))
        self.assertIs(records.approve(str(pending.request_id), consent), approved)
        records.deny(str(pending.request_id))
        self.assertFalse(records.current(approved))
        with self.assertRaisesRegex(EnrollmentRequestError, "enrollment_denied"):
            records.prove(proof, lambda *_: True)

    def test_approved_attempts_keep_the_capacity_bound_and_completed_attempts_release_it(self):
        now = 0
        records = PendingEnrollments(lambda: now)
        approved = []
        for _ in range(MAX_PENDING):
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
            approved.append(
                records.approve(str(pending.request_id), EnrollmentConsent("admin", "browser", 1))
            )
        now = 365 * 24 * 60 * 60
        with self.assertRaisesRegex(EnrollmentRequestError, "enrollment_capacity"):
            records.begin(payload())
        records.record_delivery(approved[0], "issued-token")
        delivered = records.pairing_delivery(
            approved[0].request.operation.hex, approved[0].request_id.hex, "issued-token", "admin"
        )
        records.complete_pairing(delivered)
        now += RETAIN_SECONDS
        self.assertIsNotNone(records.begin(payload()))
