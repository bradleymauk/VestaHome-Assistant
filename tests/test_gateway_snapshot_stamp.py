"""Synthetic stamp metadata admission; no authority, data stores or network."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from custom_components.vestahome.gateway_snapshot_stamp import MAX_BYTES, SnapshotStamp, decode
from tools.check_gateway_snapshot_stamp import check_document, read_vectors

STAMP = SnapshotStamp("coordinator-a", "history-a", "11111111-1111-4111-8111-111111111111", 0)


def encoded(**changes):
    value = {
        "version": 1,
        "coordinator": STAMP.coordinator,
        "history": STAMP.history,
        "collection": STAMP.collection,
        "generation": "0",
    }
    return json.dumps(value | changes).encode()


class SnapshotStampTests(unittest.TestCase):
    def test_bounds_scalars_and_canonical_metadata(self):
        self.assertEqual(decode(encoded().ljust(MAX_BYTES)), STAMP)
        self.assertIsNone(decode(encoded().ljust(MAX_BYTES + 1)))
        for value in (None, [], "{}", b"\xff", b"", b"[]", encoded(version=1.0)):
            self.assertIsNone(decode(value))
        for generation in ("-1", "01", "1.0", "1e0", " 1", "9223372036854775808", 1, True):
            self.assertIsNone(decode(encoded(generation=generation)))
        self.assertEqual(decode(encoded(generation=str(2**63 - 1))).generation, 2**63 - 1)
        self.assertIsNone(decode(encoded().replace(b'"version": 1', b'"version": 1,"version": 1')))
        self.assertIsNone(decode(encoded(coordinator="\ud800")))
        self.assertIsNone(decode(encoded(history=STAMP.coordinator)))
        self.assertIsNone(decode(encoded(extra="not allowed")))

    def test_explicit_hash_checker_fails_closed(self):
        document = {
            "version": 1,
            "cases": [{"id": "valid", "json": encoded().decode(), "accepted": True}],
        }
        data = json.dumps(document).encode()
        with tempfile.TemporaryDirectory(prefix="vestahome-snapshot-vector-test-") as root:
            path = Path(root) / "vectors.json"
            path.write_bytes(data)
            self.assertEqual(read_vectors(path, hashlib.sha256(data).hexdigest()), 1)
            with self.assertRaises(ValueError):
                read_vectors(path, "0" * 64)
        document["cases"][0]["accepted"] = False
        with self.assertRaises(ValueError):
            check_document(document)
