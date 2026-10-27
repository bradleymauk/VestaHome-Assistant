"""Synthetic codec boundaries; no HA runtime, storage, network or authority."""

import json
import unittest

from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.gateway_library_adoption_wire import (
    MAX_BYTES,
    AdoptionEnvelope,
    read_request,
    read_response,
)
from custom_components.vestahome.gateway_library_mutation_wire import read_request as mutation
from tools.check_gateway_library_adoption import check_document


def request():
    return {
        "version": 1,
        "kind": "library-adoption",
        "request": "11111111-1111-4111-8111-111111111111",
        "phase": "prepare",
        "proposal": {
            "stamp": {
                "version": 1,
                "coordinator": "coordinator-a",
                "history": "history-a",
                "collection": "22222222-2222-4222-8222-222222222222",
                "generation": "7",
            },
            "catalog": {"id": "synthetic", "revision": "1", "sha256": "0" * 64},
            "command": "adopt_saved_copies",
            "categories": [],
            "boards": [
                {
                    "source": "0",
                    "id": "33333333-3333-4333-8333-333333333333",
                    "name": "Private: saved",
                    "category": "44444444-4444-4444-8444-444444444444",
                    "category_revision": "1",
                    "captured": "2026-10-26T12:34:56.123456Z",
                    "message": json.loads(LogicalMessage.blank().to_json()),
                }
            ],
        },
        "token": None,
    }


class AdoptionWireTests(unittest.TestCase):
    def test_owned_round_trip_and_redaction(self):
        data = json.dumps(request()).encode()
        original = read_request(data)
        self.assertIsNotNone(original)
        self.assertEqual(data, original.encode())
        self.assertNotIn("Private", repr(original))
        self.assertIsNone(mutation(data))
        self.assertIsNone(read_request(bytearray(data)))

    def test_raw_byte_and_depth_budgets(self):
        for data in (
            b"",
            b"\xff",
            b"\xc0\xaf",
            b"\xef\xbb\xbf{}",
            b"[" * 20 + b"]" * 20,
            b" " * (MAX_BYTES + 1),
        ):
            with self.subTest(size=len(data)):
                self.assertIsNone(read_request(data))
        data = json.dumps(request()).encode()
        self.assertIsNotNone(read_request(data + b" " * (MAX_BYTES - len(data))))
        self.assertIsNone(read_response(b" " * (MAX_BYTES + 1), read_request(data)))

    def test_forged_original_is_revalidated(self):
        for original in (None, object(), AdoptionEnvelope(b"{}")):
            self.assertIsNone(read_response(b"{}", original))

    def test_rejects_payloads_without_echoing_or_throwing(self):
        for field in ("version", "kind", "request", "phase", "proposal", "token"):
            for value in (None, True, 1, [], {}):
                data = request()
                data[field] = value
                with self.subTest(field=field, value=value):
                    # These two replacements preserve the original valid field.
                    if (field == "token" and value is None) or (
                        field == "version" and type(value) is int and value == 1
                    ):
                        continue
                    self.assertIsNone(read_request(json.dumps(data).encode()))

    def test_hash_bound_checker_case_admission(self):
        data = {
            "version": 1,
            "cases": [
                {
                    "name": "synthetic",
                    "request": json.dumps(request()),
                    "response": None,
                    "accepted": True,
                }
            ],
        }
        self.assertEqual(1, check_document(json.dumps(data)))
        data["cases"][0]["accepted"] = False
        with self.assertRaisesRegex(ValueError, "admission mismatch"):
            check_document(json.dumps(data))

    def test_strict_nested_member_and_scalar_validation(self):
        raw = json.dumps(request())
        for invalid in (
            raw.replace('"rows": 6', '"rows": 6, "rows": 6'),
            raw.replace('"Private: saved"', '"\\ud800"'),
            raw + "{}",
        ):
            self.assertIsNone(read_request(invalid.encode()))
