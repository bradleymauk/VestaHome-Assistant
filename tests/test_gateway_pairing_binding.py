"""Independent typed binding transitions; no HA, token, store or socket access."""

import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from custom_components.vestahome.gateway_pairing_binding import PairingBinding, PairingReply
from tools.check_gateway_pairing_candidate import check_document, read_vectors

ROOT = "https://ha.invalid/"


class BindingTests(unittest.TestCase):
    def test_pair_resume_and_unpair_have_distinct_non_authorizing_outcomes(self):
        for operation, previous, epoch, state, retained in (
            ("pair", "0", "1", "approved", True),
            ("resume", "5", "5", "resumed", True),
            ("unpair", "5", "5", "unpaired", False),
        ):
            owner = PairingBinding(ROOT, "coordinator-a")
            generation = owner.begin(operation, "client-a", "challenge-a", previous, True)
            reply = PairingReply(ROOT, "coordinator-a", "client-a", "challenge-a", epoch, state)
            self.assertEqual(owner.accept(generation, True, True, reply), (True, retained))
            self.assertEqual(owner.accept(generation, True, True, reply), (False, False))
            self.assertNotIn("client-a", repr(reply))

    def test_supersession_invalid_replacement_and_cancel_do_not_accept_old_results(self):
        owner = PairingBinding(ROOT, "id")
        first = owner.begin("pair", "id", "first", "0", True)
        self.assertEqual(owner.begin("pair", "id", "first", "0", False), 0)
        original = PairingReply(ROOT, "id", "id", "first", "1", "approved")
        self.assertEqual(owner.accept(first, True, True, original), (True, True))
        second = owner.begin("pair", "id", "second", "0", True)
        reply = PairingReply(ROOT, "id", "id", "second", "1", "approved")
        self.assertEqual(owner.accept(first, True, True, reply), (False, False))
        self.assertEqual(owner.accept(second, True, True, reply), (True, True))
        third = owner.begin("pair", "id", "third", "0", True)
        owner.cancel()
        self.assertEqual(owner.accept(third, True, True, reply), (False, False))

    def test_invalid_typed_fields_and_counter_exhaustion_are_rejected(self):
        owner = PairingBinding(ROOT, "id")
        for epoch in (None, 0, "00", "-1", " 0", "9223372036854775808", "x" * 10000):
            self.assertEqual(owner.begin("pair", "id", "id", epoch, True), 0)
        self.assertEqual(owner.begin("pair", "x" * 129, "id", "0", True), 0)
        owner._generation = 2**63 - 1
        self.assertEqual(owner.begin("pair", "id", "id", "0", True), 0)

    def test_untrusted_transport_mismatched_metadata_and_stale_epochs_consume_reply(self):
        baseline = PairingReply(ROOT, "id", "client", "challenge", "5", "resumed")
        for changes in (
            {"origin": "https://other.invalid/"},
            {"coordinator": "other"},
            {"client": "other"},
            {"challenge": "other"},
            {"epoch": "6"},
            {"epoch": "4"},
            {"epoch": "0"},
            {"epoch": True},
            {"state": "approved"},
        ):
            owner = PairingBinding(ROOT, "id")
            generation = owner.begin("resume", "client", "challenge", "5", True)
            self.assertEqual(
                owner.accept(generation, True, True, replace(baseline, **changes)), (False, False)
            )
            self.assertEqual(owner.accept(generation, True, True, baseline), (False, False))
        for protected, authenticated in ((False, True), (True, False), ("true", True)):
            owner = PairingBinding(ROOT, "id")
            generation = owner.begin("resume", "client", "challenge", "5", True)
            self.assertEqual(
                owner.accept(generation, protected, authenticated, baseline), (False, False)
            )


class CandidateHarnessTests(unittest.TestCase):
    def corpus(self):
        return {
            "version": 1,
            "status": "candidateBindingOnly",
            "binding": {"origin": ROOT, "coordinator": "id"},
            "request": {
                "operation": "pair",
                "client": "client",
                "challenge": "challenge",
                "epoch": "0",
                "confirmed": True,
            },
            "reply": {
                "origin": ROOT,
                "coordinator": "id",
                "client": "client",
                "challenge": "challenge",
                "epoch": "1",
                "state": "approved",
            },
            "transport": {"protected": True, "authenticated": True},
            "cases": [{"id": "approved", "begin": True, "accept": True, "retained": True}],
        }

    def test_explicit_hash_bound_file_is_checked_without_importing_contracts(self):
        with tempfile.TemporaryDirectory(prefix="vestahome-pairing-vector-") as temporary:
            path = Path(temporary) / "candidate.json"
            data = json.dumps(self.corpus()).encode()
            path.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            self.assertEqual(read_vectors(path, digest), 1)
            with self.assertRaises(ValueError):
                read_vectors(path, "0" * 64)
            path.write_text('{"version":1,"version":1}', encoding="utf-8")
            with self.assertRaises(ValueError):
                read_vectors(path, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_unknown_overrides_duplicate_ids_wrong_expected_types_and_results_fail(self):
        for mode in ("duplicate", "unknown", "type", "result", "request", "version"):
            corpus = self.corpus()
            if mode == "duplicate":
                corpus["cases"] *= 2
            elif mode == "unknown":
                corpus["cases"][0]["unknown"] = True
            elif mode == "type":
                corpus["cases"][0]["begin"] = "true"
            elif mode == "result":
                corpus["cases"][0]["accept"] = False
            elif mode == "request":
                corpus["cases"][0]["request"] = {"credential": "synthetic-private"}
            else:
                corpus["version"] = True
            with self.assertRaises(ValueError):
                check_document(corpus)
