"""Read-only synthetic receipts; no disk ledger, socket or real HA principal."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from custom_components.vestahome.gateway_pairing_json import read_document as read_pairing
from custom_components.vestahome.gateway_reconciliation import (
    MAX_BYTES,
    matches_commit,
    read_document,
)
from tools.check_gateway_reconciliation import check_document, merge, read_vectors

QUERY = {
    "version": 1,
    "kind": "reconcile-request",
    "coordinator": "coordinator-a",
    "history": "history-a",
    "client": "client-a",
    "challenge": "lookup-a",
    "operationId": "operation-a",
}
REVIEW = {
    "version": 1,
    "kind": "review",
    "operation": "pair",
    "coordinator": "coordinator-a",
    "client": "client-a",
    "challenge": "original-a",
    "epoch": "0",
    "revision": "4",
    "review": "review-a",
    "scopes": ["content"],
    "boards": ["board-a"],
}
RESULT = REVIEW | {"kind": "result", "state": "approved", "epoch": "5"}
RESPONSE = QUERY | {
    "kind": "reconcile-result",
    "status": "committed",
    "revision": "5",
    "review": REVIEW,
    "result": RESULT,
}


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode()


class ReconciliationTests(unittest.TestCase):
    def test_committed_pair_and_unpair_require_exact_original_review_and_lookup(self):
        query, review, response = (
            read_document(encode(QUERY)),
            read_pairing(encode(REVIEW)),
            read_document(encode(RESPONSE)),
        )
        self.assertTrue(matches_commit(query, review, response))
        self.assertNotIn("client-a", repr(response))
        self.assertEqual(response.revision, "5")
        self.assertIsNotNone(response.review)
        for name in ("coordinator", "history", "client", "challenge", "operationId"):
            self.assertFalse(
                matches_commit(read_document(encode(QUERY | {name: "different"})), review, response)
            )
        self.assertFalse(matches_commit(None, review, response))
        self.assertFalse(matches_commit(response, review, response))
        unpair_review = REVIEW | {"operation": "unpair", "epoch": "3"}
        unpair = RESPONSE | {
            "review": unpair_review,
            "result": RESULT | {"operation": "unpair", "epoch": "3", "state": "unpaired"},
        }
        self.assertTrue(
            matches_commit(
                query, read_pairing(encode(unpair_review)), read_document(encode(unpair))
            )
        )

    def test_unknown_and_expired_never_confirm_commit_or_contain_private_snapshots(self):
        query, review = read_document(encode(QUERY)), read_pairing(encode(REVIEW))
        for status in ("unknown", "expired"):
            response = QUERY | {"kind": "reconcile-result", "status": status}
            self.assertIsNotNone(read_document(encode(response)))
            self.assertFalse(matches_commit(query, review, read_document(encode(response))))
            self.assertIsNone(read_document(encode(response | {"review": REVIEW})))

    def test_malformed_bytes_duplicates_bounds_and_changed_receipts_fail_closed(self):
        for data in (
            b"",
            b"\xff",
            b"[]",
            b"null",
            b"NaN",
            "not bytes",
            b"[" * 2000 + b"]" * 2000,
            b" " * (MAX_BYTES + 1),
            encode(RESPONSE).replace(b'"version":1', b'"version":1,"version":1'),
            encode(RESPONSE).replace(
                b'"review":{"version":1', b'"review":{"version":1,"version":1'
            ),
        ):
            self.assertIsNone(read_document(data))
        for patch in (
            {"version": 1.0},
            {"history": None},
            {"kind": "other"},
            {"challenge": "a" * 129},
            {"operationId": "bad/id"},
            {"client": "\ud800"},
            {"coordinator": False},
            {"revision": "6"},
            {"revision": "05"},
            {"revision": "9223372036854775808"},
            {"review": None},
            {"result": None},
            {"result": RESULT | {"epoch": "6"}},
            {"result": RESULT | {"boards": ["board-b"]}},
            {"status": "unauthorized"},
        ):
            self.assertIsNone(read_document(encode(RESPONSE | patch)))
        self.assertIsNotNone(read_document(encode(RESPONSE).ljust(MAX_BYTES)))

    def test_checker_is_explicit_hash_bound_and_does_not_promote_candidates(self):
        case = {
            "id": "pair",
            "query": {},
            "review": {},
            "response": {},
            "queryValid": True,
            "reviewValid": True,
            "responseValid": True,
            "commit": True,
        }
        document = {
            "version": 1,
            "status": "candidateReconciliationOnly",
            "query": QUERY,
            "review": REVIEW,
            "response": RESPONSE,
            "cases": [case],
        }
        self.assertEqual(check_document(document), 1)
        self.assertEqual(merge({"a": 1}, {"$omit": ["a"]}), {})
        with self.assertRaises(ValueError):
            merge({}, {}, 5)
        for patch in ({"commit": False}, {"id": "bad/id"}, {"queryValid": 1}):
            with self.assertRaises(ValueError):
                check_document(document | {"cases": [case | patch]})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            data = encode(document)
            path.write_bytes(data)
            self.assertEqual(read_vectors(path, hashlib.sha256(data).hexdigest()), 1)
            with self.assertRaises(ValueError):
                read_vectors(path, "0" * 64)
