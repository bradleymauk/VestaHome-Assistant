"""Product presence and explicit shared-vector admission, never a real HA server."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from custom_components.vestahome.discovery import MAX_BYTES, RESPONSE, matches
from tools.check_gateway_discovery import check_document, read_vectors


class DiscoveryTests(unittest.TestCase):
    def test_response_and_strict_byte_boundary(self):
        self.assertTrue(matches(RESPONSE))
        self.assertTrue(matches(RESPONSE.ljust(MAX_BYTES)))
        for data in (
            RESPONSE.ljust(MAX_BYTES + 1),
            bytearray(RESPONSE),
            b"\xef\xbb\xbf" + RESPONSE,
            b'{"product":"\xff","discovery_version":1}',
            b'{"product":"vestahome-assistant","discovery_version":1.0}',
            b'{"product":"vestahome-assistant","discovery_version":true}',
            b'{"product":"vestahome-assistant","discovery_version":1,"x":null}',
            b'{"product":"other","product":"vestahome-assistant","discovery_version":1}',
        ):
            self.assertFalse(matches(data))

    def test_explicit_checker_requires_exact_hash_and_expectations(self):
        document = {
            "version": 1,
            "cases": [{"id": "product", "json": RESPONSE.decode(), "matches": True}],
        }
        self.assertEqual(check_document(document), 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "discovery.json"
            data = json.dumps(document).encode()
            path.write_bytes(data)
            self.assertEqual(read_vectors(path, hashlib.sha256(data).hexdigest()), 1)
            with self.assertRaises(ValueError):
                read_vectors(path, "0" * 64)
        for invalid in (
            document | {"version": True},
            document | {"cases": document["cases"] * 2},
            document | {"cases": [{"id": "wrong", "json": "{}", "matches": True}]},
            document | {"cases": [{"id": "large", "json": " " * 8193, "matches": False}]},
        ):
            with self.assertRaises(ValueError):
                check_document(invalid)
