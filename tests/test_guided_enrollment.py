"""Synthetic first-contact enrollment admission. No HA instance or credentials."""

import base64
import json
import unittest
import uuid

from custom_components.vestahome.guided_enrollment import (
    MAX_PENDING,
    PENDING_SECONDS,
    RETAIN_SECONDS,
    EnrollmentConsent,
    EnrollmentRequestError,
    PendingEnrollments,
)


def payload(operation=None, **changes):
    request = {
        "version": 1,
        "operation": str(operation or uuid.uuid4()),
        "label": "Synthetic computer",
        "client_key": base64.urlsafe_b64encode(bytes(range(32))).rstrip(b"=").decode(),
    }
    request.update(changes)
    return json.dumps(request).encode()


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
        now = PENDING_SECONDS
        self.assertIsNone(records.pairing_delivery(*args))
