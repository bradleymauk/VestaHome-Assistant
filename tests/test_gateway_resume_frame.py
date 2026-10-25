"""Synthetic Resume matching/checker regressions; no runtime cross-checkout dependency."""

import copy
import hashlib
import json
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from custom_components.vestahome.gateway_client_frame import matches_resume, read_resume
from tools.check_gateway_resume_frame import check_document, read_vectors

REQUEST = {
    "version": 1,
    "kind": "resume-request",
    "client": "client-a",
    "challenge": "challenge-a",
    "coordinator": "coordinator-a",
    "history": "history-a",
    "identityRevision": "3",
    "request": {
        "version": 1,
        "kind": "request",
        "operation": "resume",
        "coordinator": "coordinator-a",
        "client": "client-a",
        "challenge": "challenge-a",
        "epoch": "2",
        "revision": "4",
        "review": "review-a",
        "scopes": ["content"],
        "boards": ["board-a"],
    },
}
RESULT = {key: value for key, value in REQUEST.items() if key != "request"} | {
    "kind": "resume-result",
    "result": REQUEST["request"] | {"kind": "result", "state": "resumed"},
}


def frame(value):
    return read_resume(json.dumps(value).encode())


def corpus():
    return {
        "version": 1,
        "status": "candidateResumeFrameOnly",
        "samples": {"request": REQUEST, "result": RESULT},
        "decode": [{"id": "valid", "sample": "request", "patch": {}, "valid": True}],
        "matches": [{"id": "exact", "request": {}, "result": {}, "match": True}],
    }


class ResumeFrameTests(unittest.TestCase):
    def test_exact_retained_match_is_pure_immutable_metadata_not_consumption(self):
        request, response = frame(REQUEST), frame(RESULT)
        self.assertTrue(matches_resume(request, response))
        self.assertTrue(matches_resume(request, response))
        self.assertNotIn("history-a", repr(request))
        with self.assertRaises(FrozenInstanceError):
            request.history = "other"
        for left, right in (
            (None, response),
            (request, None),
            (response, response),
            (request, request),
        ):
            self.assertFalse(matches_resume(left, right))

    def test_each_saved_context_or_permission_difference_denies_result(self):
        request = frame(REQUEST)
        for name, value in (("history", "other"), ("identityRevision", "4")):
            self.assertFalse(matches_resume(request, frame(RESULT | {name: value})))
        for name, value in (
            ("client", "other"),
            ("coordinator", "other"),
            ("challenge", "other"),
            ("epoch", "3"),
            ("revision", "5"),
            ("review", "other"),
            ("scopes", ["content", "credential"]),
            ("boards", []),
        ):
            changed = copy.deepcopy(RESULT)
            changed["result"][name] = value
            if name in ("client", "coordinator", "challenge"):
                changed[name] = value
            decoded = frame(changed)
            self.assertIsNotNone(decoded)
            self.assertFalse(matches_resume(request, decoded))

    def test_hash_bound_file_checker_rejects_wrong_hash_and_oversized_input(self):
        data = json.dumps(corpus()).encode()
        with tempfile.TemporaryDirectory(prefix="vestahome-resume-vector-test-") as directory:
            path = Path(directory) / "vectors.json"
            path.write_bytes(data)
            self.assertEqual(read_vectors(path, hashlib.sha256(data).hexdigest()), 2)
            for digest in ("0" * 64, "invalid"):
                with self.assertRaises(ValueError):
                    read_vectors(path, digest)
            path.write_bytes(b" " * (128 * 1024 + 1))
            with self.assertRaises(ValueError):
                read_vectors(path, "0" * 64)

    def test_checker_requires_strict_case_identity_schema_and_expected_results(self):
        patches = (
            None,
            {"extra": True},
            {"version": True},
            {"status": "installed"},
            {"samples": {}},
            {"decode": []},
            {"decode": [{}]},
            {"decode": [{"id": "bad", "sample": "other", "patch": {}, "valid": True}]},
            {"decode": [{"id": "bad", "sample": "request", "patch": {}, "valid": False}]},
            {"decode": [{"id": "bad", "sample": "request", "patch": {}, "valid": 1}]},
            {"matches": [{"id": "valid", "request": {}, "result": {}, "match": True}]},
        )
        for patch in patches:
            with self.assertRaises(ValueError):
                check_document(corpus() | patch if isinstance(patch, dict) else patch)
        document = corpus()
        document["samples"] = {"request": {}, "result": {}}
        with self.assertRaises(ValueError):
            check_document(document)
