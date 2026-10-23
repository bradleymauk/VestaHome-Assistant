"""Pure decoder/permission snapshot regressions, no HA or real configuration."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from custom_components.vestahome.gateway_pairing_binding import PairingBinding, PairingReply
from custom_components.vestahome.gateway_pairing_json import (
    MAX_BYTES,
    matches_review,
    read_document,
)
from tools.check_gateway_pairing_wire import _apply, check_document, read_vectors

BASE = {
    "version": 1,
    "kind": "review",
    "operation": "pair",
    "coordinator": "coordinator-a",
    "client": "client-a",
    "challenge": "challenge-a",
    "epoch": "0",
    "revision": "4",
    "review": "review-a",
    "scopes": ["board-profile", "content", "credential"],
    "boards": ["board-a", "board-b"],
}
RESULT = BASE | {"kind": "result", "epoch": "5", "state": "approved"}


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


class PairingJsonTests(unittest.TestCase):
    def test_checker_bounds_replacement_expansion_before_allocation(self):
        with self.assertRaises(ValueError):
            _apply("a" * 1024, [["a", "b" * 1024]])
        with self.assertRaises(ValueError):
            _apply("a" * (MAX_BYTES + 2), [])

    def test_distinct_exchanges_and_exact_permission_comparison(self):
        for operation, epoch, state in (
            ("pair", "0", "approved"),
            ("resume", "3", "resumed"),
            ("unpair", "3", "unpaired"),
        ):
            review = read_document(encode(BASE | {"operation": operation, "epoch": epoch}))
            result = read_document(
                encode(
                    RESULT
                    | {
                        "operation": operation,
                        "epoch": "5" if epoch == "0" else epoch,
                        "state": state,
                    }
                )
            )
            self.assertTrue(matches_review(review, result))
            self.assertNotIn("client-a", repr(result))
        review = read_document(encode(BASE))
        for patch in (
            {"coordinator": "other"},
            {"client": "other"},
            {"challenge": "other"},
            {"revision": "3"},
            {"review": "other"},
            {"scopes": ["content"]},
            {"boards": ["board-a"]},
            {"boards": ["board-a", "board-b", "board-c"]},
        ):
            result = read_document(encode(RESULT | patch))
            self.assertIsNotNone(result)
            self.assertFalse(matches_review(review, result))
        self.assertFalse(matches_review(None, None))
        self.assertFalse(
            matches_review(
                read_document(encode(BASE | {"kind": "request"})), read_document(encode(RESULT))
            )
        )

    def test_malformed_bytes_duplicates_scalars_and_budgets_are_rejected(self):
        for payload in (
            b"",
            b"\xff",
            b"[]",
            b"null",
            b"{}",
            b"NaN",
            b"\xef\xbb\xbf{}",
            b'{"kind":"result","x":[[[[[0]]]]]}',
            b"[" * 2000 + b"]" * 2000,
            encode(RESULT).replace(b'"version":1', b'"version":1,"version":1'),
            encode(RESULT).replace(b'"version":1', b'"version":1,"\\u0076ersion":1'),
            b" " * (MAX_BYTES + 1),
            "not bytes",
            bytearray(b"{}"),
        ):
            self.assertIsNone(read_document(payload))
        for patch in (
            {"version": True},
            {"version": 1.0},
            {"version": 2},
            {"Client": "other"},
            {"origin": "https://ha.invalid/"},
            {"token": "synthetic"},
            {"admin": True},
            {"client": ""},
            {"client": "a" * 129},
            {"client": "\ud800"},
            {"client": None},
            {"client": False},
            {"client": "caf\u00e9"},
            {"challenge": "a/b"},
            {"review": None},
            {"coordinator": []},
            {"epoch": "05"},
            {"epoch": "0"},
            {"epoch": "9223372036854775808"},
            {"epoch": 5},
            {"epoch": "0" * 20},
            {"revision": "-1"},
            {"scopes": []},
            {"scopes": ["publish"]},
            {"scopes": ["content", "content"]},
            {"scopes": ["credential", "content"]},
            {"scopes": [1]},
            {"scopes": "content"},
            {"boards": ["b", "a"]},
            {"boards": ["a", "a"]},
            {"boards": [False]},
            {"boards": [f"b{index:04d}" for index in range(1025)]},
            {"operation": "reconcile"},
            {"state": "resumed"},
        ):
            self.assertIsNone(read_document(encode(RESULT | patch)))
        self.assertIsNotNone(read_document(encode(RESULT).ljust(MAX_BYTES)))
        self.assertIsNotNone(read_document(encode(RESULT | {"epoch": "9223372036854775807"})))

    def test_decoder_does_not_bypass_binding_cancellation_or_replay(self):
        review, result = read_document(encode(BASE)), read_document(encode(RESULT))
        self.assertTrue(matches_review(review, result))
        owner = PairingBinding("https://ha.invalid/", review.coordinator)
        generation = owner.begin(
            review.operation, review.client, review.challenge, review.epoch, True
        )
        reply = PairingReply(
            "https://ha.invalid/",
            result.coordinator,
            result.client,
            result.challenge,
            result.epoch,
            result.state,
        )
        owner.cancel()
        self.assertEqual(owner.accept(generation, True, True, reply), (False, False))
        current = owner.begin(review.operation, review.client, review.challenge, review.epoch, True)
        self.assertEqual(owner.accept(generation, True, True, reply), (False, False))
        self.assertEqual(owner.accept(current, True, True, reply), (True, True))
        self.assertEqual(owner.accept(current, True, True, reply), (False, False))

    def test_candidate_checker_is_explicit_hash_bound_and_rejects_invalid_cases(self):
        document = {
            "version": 1,
            "status": "candidateWireOnly",
            "review": encode(BASE).decode(),
            "result": encode(RESULT).decode(),
            "cases": [
                {
                    "id": "pair",
                    "review": [],
                    "result": [],
                    "reviewValid": True,
                    "resultValid": True,
                    "match": True,
                }
            ],
        }
        self.assertEqual(check_document(document), 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            data = encode(document)
            path.write_bytes(data)
            self.assertEqual(read_vectors(path, hashlib.sha256(data).hexdigest()), 1)
            with self.assertRaises(ValueError):
                read_vectors(path, "0" * 64)
        for patch in ({"status": "installed"}, {"cases": []}, {"version": True}):
            with self.assertRaises(ValueError):
                check_document(document | patch)
        for case_patch in (
            {"match": False},
            {"id": "bad/id"},
            {"result": [["absent", "x"]]},
            {"reviewValid": 1},
        ):
            with self.assertRaises(ValueError):
                check_document(document | {"cases": [document["cases"][0] | case_patch]})
