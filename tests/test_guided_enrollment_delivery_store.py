"""Synthetic encrypted receipt and lost-response evidence."""

import tempfile
import unittest
from pathlib import Path

from custom_components.vestahome.guided_enrollment_delivery_store import EnrollmentDeliveryStore


class EnrollmentDeliveryStoreTests(unittest.TestCase):
    def test_uncertain_and_issued_are_stable_across_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "delivery.sqlite3"
            self.assertEqual(
                EnrollmentDeliveryStore(path).reserve("operation", "key").state, "reserved"
            )
            reopened = EnrollmentDeliveryStore(path)
            self.assertEqual(reopened.reserve("operation", "key").state, "uncertain")
            self.assertEqual(reopened.reserve("operation", "different").state, "conflict")
            with self.assertRaises(ValueError):
                reopened.commit("operation", "different", b"wrong envelope")
            reopened.commit("operation", "key", b"synthetic encrypted envelope")
            recovered = EnrollmentDeliveryStore(path).reserve("operation", "key")
            self.assertEqual(recovered.state, "issued")
            self.assertEqual(recovered.envelope, b"synthetic encrypted envelope")
            with self.assertRaises(ValueError):
                reopened.commit("operation", "key", b"second envelope")
