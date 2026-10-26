"""Candidate metadata and real retained SQL outcomes, synthetic data only."""

import json
import unittest
from dataclasses import replace

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.gateway_library_mutation_wire import (
    encode_response,
    read_request,
    read_response,
)
from custom_components.vestahome.library_receipts import OperationResult, OperationToken
from tools.check_gateway_library_mutation import check_document

COLLECTION = "11111111-1111-4111-8111-111111111111"
ITEM = "44444444-4444-4444-8444-444444444444"
TOKEN = OperationToken(COLLECTION, 12, "22222222-2222-4222-8222-222222222222")


def request(phase="prepare"):
    return {
        "version": 1,
        "kind": "library-mutation",
        "request": "33333333-3333-4333-8333-333333333333",
        "phase": phase,
        "proposal": {
            "stamp": {
                "version": 1,
                "coordinator": "coordinator-a",
                "history": "history-a",
                "collection": COLLECTION,
                "generation": "7",
            },
            "command": "rename",
            "identity": ITEM,
            "revision": "3",
            "name": "Synthetic",
            "category": None,
        },
        "token": None
        if phase == "prepare"
        else {"collection": COLLECTION, "sequence": "12", "nonce": TOKEN.nonce},
    }


def data(value):
    return json.dumps(value).encode("utf-8")


class MutationWireTests(unittest.TestCase):
    def test_prepare_execute_lookup_and_fixed_failures_are_correlated(self):
        for phase, outcome in (
            ("prepare", TOKEN),
            ("execute", OperationResult(8, ((ITEM, 4),))),
            ("reconcile", None),
            ("reconcile", OperationResult(7, ((ITEM, 3),))),
        ):
            expected = read_request(data(request(phase)))
            response = encode_response(expected, outcome)
            self.assertIsNotNone(read_response(response, expected))
            self.assertIsNone(read_response(response, replace(expected, request=TOKEN.nonce)))
            for code in ("conflict", "denied", "expired", "invalid", "unavailable"):
                self.assertIsNotNone(
                    read_response(encode_response(expected, failure=code), expected)
                )
        with self.assertRaises(LibraryError):
            encode_response(expected, failure="private upstream text")

    def test_ill_formed_original_bytes_types_duplicates_and_names_fail_closed(self):
        original = data(request())
        for value in (
            None,
            [],
            b"",
            b"\xff",
            original + b" " * 4096,
            original.replace(b'"version": 1', b'"version": 1.0', 1),
            original.replace(b'"revision": "3"', b'"revision":"3","revision":"3"'),
            original.replace(b"Synthetic", b"\\ud800"),
        ):
            self.assertIsNone(read_request(value))
        for name in (None, "", " ", " untrimmed", "x" * 81):
            value = request()
            value["proposal"]["name"] = name
            self.assertIsNone(read_request(data(value)))

    def test_tampered_token_or_outcome_cannot_acknowledge_a_different_edit(self):
        expected = read_request(data(request("execute")))
        value = json.loads(encode_response(expected, OperationResult(8, ((ITEM, 4),))))
        for field, replacement in (
            ("generation", "9"),
            ("revision", "5"),
            ("identity", TOKEN.nonce),
        ):
            changed = json.loads(data(value))
            changed["result"][field] = replacement
            self.assertIsNone(read_response(data(changed), expected))
        value["token"]["sequence"] = "13"
        self.assertIsNone(read_response(data(value), expected))
        with self.assertRaises(LibraryError):
            encode_response(expected, OperationResult(8, ((ITEM, 4), (TOKEN.nonce, 1))))

    def test_checker_rejects_ambiguous_case_metadata(self):
        value = {
            "version": 1,
            "cases": [
                {
                    "name": "prepare",
                    "request": data(request()).decode(),
                    "response": None,
                    "accepted": True,
                }
            ],
        }
        self.assertEqual(check_document(data(value)), 1)
        value["cases"].append(value["cases"][0])
        with self.assertRaises(ValueError):
            check_document(data(value))
