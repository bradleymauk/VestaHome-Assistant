"""Synthetic offline candidate envelopes, never endpoint or runtime authority proof."""

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from custom_components.vestahome.gateway_exchange import (
    MAX_BYTES,
    matches_describe,
    matches_failure,
    matches_mutation,
    read_document,
)
from custom_components.vestahome.gateway_pairing_json import read_document as read_pairing
from tools.check_gateway_exchange import check_document, read_vectors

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
COMMON = {
    "version": 1,
    "coordinator": "coordinator-a",
    "history": "history-a",
    "client": "client-a",
    "challenge": "original-a",
    "operationId": "operation-a",
}
REQUEST = COMMON | {"kind": "mutation-request", "request": REVIEW | {"kind": "request"}}
RESPONSE = COMMON | {
    "kind": "mutation-result",
    "revision": "5",
    "review": REVIEW,
    "result": REVIEW | {"kind": "result", "epoch": "5", "state": "approved"},
}
DESCRIBE = {
    "version": 1,
    "kind": "describe-request",
    "client": "client-a",
    "challenge": "describe-a",
}
DESCRIBED = DESCRIBE | {
    "kind": "describe-result",
    "coordinator": "coordinator-a",
    "history": "history-a",
}
FAILURE = {
    "version": 1,
    "kind": "failure",
    "client": "client-a",
    "challenge": "original-a",
    "operation": "pair",
    "operationId": "operation-a",
    "code": "denied",
}


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode()


class ExchangeTests(unittest.TestCase):
    def test_describe_only_correlates_and_does_not_approve_a_changed_identity(self):
        query = read_document(encode(DESCRIBE))
        for patch in ({}, {"coordinator": "other", "history": "other"}):
            # A match is intentionally not trusted installation confirmation.
            self.assertTrue(matches_describe(query, read_document(encode(DESCRIBED | patch))))
        for patch in ({"client": "other"}, {"challenge": "other"}):
            self.assertFalse(matches_describe(query, read_document(encode(DESCRIBED | patch))))
        self.assertFalse(matches_describe(None, query))
        self.assertFalse(matches_describe(query, query))

    def test_pair_and_unpair_match_exact_retained_intent_review_and_receipt(self):
        query, review, response = (
            read_document(encode(REQUEST)),
            read_pairing(encode(REVIEW)),
            read_document(encode(RESPONSE)),
        )
        self.assertTrue(matches_mutation(query, review, response))
        self.assertNotIn("client-a", repr(response))
        self.assertEqual(response.revision, "5")
        for name in ("history", "operationId"):
            self.assertFalse(
                matches_mutation(query, review, read_document(encode(RESPONSE | {name: "other"})))
            )
        for name in (
            "coordinator",
            "client",
            "challenge",
            "review",
            "revision",
            "scopes",
            "boards",
        ):
            patch = {
                name: ["credential"]
                if name == "scopes"
                else []
                if name == "boards"
                else "3"
                if name == "revision"
                else "other"
            }
            self.assertFalse(
                matches_mutation(query, read_pairing(encode(REVIEW | patch)), response)
            )
        self.assertFalse(matches_mutation(query, review, query))
        self.assertFalse(matches_mutation(response, review, response))
        for values in ((None, review, response), (query, None, response), (query, review, None)):
            self.assertFalse(matches_mutation(*values))
        unpair = REVIEW | {"operation": "unpair", "epoch": "3"}
        self.assertTrue(
            matches_mutation(
                read_document(
                    encode(
                        COMMON
                        | {"kind": "mutation-request", "request": unpair | {"kind": "request"}}
                    )
                ),
                read_pairing(encode(unpair)),
                read_document(
                    encode(
                        RESPONSE
                        | {
                            "review": unpair,
                            "result": unpair | {"kind": "result", "state": "unpaired"},
                        }
                    )
                ),
            )
        )

    def test_failure_is_private_constant_correlation_never_rollback_or_retry_advice(self):
        for operation in ("pair", "unpair", "reconcile", "describe", "resume"):
            for code in ("denied", "incompatible", "stale", "unavailable", "uncertain"):
                value = FAILURE | {"operation": operation, "code": code}
                operation_id = "operation-a"
                if operation in ("describe", "resume"):
                    del value["operationId"]
                    operation_id = None
                doc = read_document(encode(value))
                valid = code != "uncertain" or operation in ("pair", "unpair")
                self.assertEqual(doc is not None, valid)
                self.assertEqual(
                    matches_failure(operation, "client-a", "original-a", operation_id, doc), valid
                )
                if doc is not None:
                    self.assertNotIn("client-a", repr(doc))
                    self.assertIsNone(doc.review)
                    self.assertIsNone(doc.coordinator)
        failure = read_document(encode(FAILURE))
        for values in (
            ("unpair", "client-a", "original-a", "operation-a"),
            ("pair", "other", "original-a", "operation-a"),
            ("pair", "client-a", "other", "operation-a"),
            ("pair", "client-a", "original-a", "other"),
        ):
            self.assertFalse(matches_failure(*values, failure))
        for name in ("review", "history", "revision", "message", "retry", "token", "user"):
            self.assertIsNone(read_document(encode(FAILURE | {name: "private"})))

    def test_malformed_utf8_duplicates_wrong_types_depth_and_budget_fail_closed(self):
        submission = encode(REQUEST)
        for data in (
            b"",
            b"\xff",
            b"[]",
            b"null",
            b"NaN",
            "not bytes",
            b"[" * 2000 + b"]" * 2000,
            b" " * (MAX_BYTES + 1),
            submission.replace(b'"version":1', b'"version":1,"version":1'),
            submission.replace(
                b'"request":{"version":1', b'"request":{"version":1,"\\u0076ersion":1'
            ),
            submission.replace(b'"version":1', b'"version":1e0'),
            submission.replace(b'"request":{', b'"request":{/*comment*/'),
            submission[:-1] + b",}",
        ):
            self.assertIsNone(read_document(data))
        self.assertIsNotNone(read_document(submission.ljust(MAX_BYTES)))
        self.assertIsNotNone(
            read_document(submission.replace(b'"request":{', b'"request":{' + b" " * (160 * 1024)))
        )
        for name in ("client", "challenge", "coordinator", "history", "operationId"):
            for invalid in (None, True, "", "bad/id", "\ud800", "a" * 129):
                self.assertIsNone(read_document(encode(REQUEST | {name: invalid})))
        for patch in (
            {"request": None},
            {"request": REVIEW},
            {"version": 1.0},
            {"kind": []},
            {"operationId": []},
        ):
            self.assertIsNone(read_document(encode(REQUEST | patch)))
        self.assertIsNotNone(read_document(encode(DESCRIBE | {"client": "a" * 128})))

    def test_mutation_cannot_submit_resume_or_exhausted_revision_or_changed_context(self):
        for patch in (
            {"operation": "resume", "epoch": "3"},
            {"revision": str(2**63 - 1)},
            {"coordinator": "other"},
            {"client": "other"},
            {"challenge": "other"},
        ):
            self.assertIsNone(
                read_document(encode(REQUEST | {"request": REQUEST["request"] | patch}))
            )
        for patch in (
            {"revision": "6"},
            {"review": None},
            {"result": None},
            {"challenge": "other"},
        ):
            self.assertIsNone(read_document(encode(RESPONSE | patch)))

    def test_checker_requires_exact_explicit_source_hash_and_valid_cases(self):
        samples = {
            "describeRequest": DESCRIBE,
            "describeResult": DESCRIBED,
            "mutationRequest": REQUEST,
            "mutationResult": RESPONSE,
            "review": REVIEW,
            "failurePair": FAILURE,
            "failureDescribe": {
                key: value for key, value in FAILURE.items() if key != "operationId"
            }
            | {"operation": "describe"},
        }
        document = {
            "version": 1,
            "status": "candidateExchangeOnly",
            "samples": samples,
            "decode": [{"id": "decode", "sample": "mutationRequest", "patch": {}, "valid": True}],
            "mutations": [
                {"id": "mutation", "request": {}, "review": {}, "response": {}, "match": True}
            ],
            "describes": [{"id": "describe", "request": {}, "response": {}, "match": True}],
            "failures": [
                {
                    "id": "failure",
                    "sample": "failurePair",
                    "patch": {},
                    "operation": "pair",
                    "client": "client-a",
                    "challenge": "original-a",
                    "operationId": "operation-a",
                    "match": True,
                }
            ],
        }
        self.assertEqual(check_document(document), 4)
        for key, value in (
            ("version", True),
            ("status", "approved"),
            ("decode", []),
            ("samples", {}),
        ):
            with self.assertRaises(ValueError):
                check_document(document | {key: value})
        for patch in (
            {"id": "describe"},
            {"id": "bad/id"},
            {"valid": False},
            {"valid": 1},
            {"sample": "other"},
            {"patch": {"$omit": ["kind"]}},
        ):
            invalid = copy.deepcopy(document)
            invalid["decode"][0].update(patch)
            with self.assertRaises(ValueError):
                check_document(invalid)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "candidate.json"
            data = encode(document)
            path.write_bytes(data)
            self.assertEqual(read_vectors(path, hashlib.sha256(data).hexdigest()), 4)
            with self.assertRaises(ValueError):
                read_vectors(path, "0" * 64)
            with self.assertRaises(ValueError):
                read_vectors(path, "bad")
