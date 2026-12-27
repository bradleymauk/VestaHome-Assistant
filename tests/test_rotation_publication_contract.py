"""Shared request vectors exercise the actual strict boundary without HA or I/O."""

import copy
import json
import unittest
from pathlib import Path

from custom_components.vestahome.connected_library_wire import parse
from custom_components.vestahome.domain.library import LibraryError


class RotationPublicationContractTests(unittest.TestCase):
    def test_shared_history_vectors_use_the_actual_bounded_parser(self):
        history = self.vectors()["historyRequests"]
        self.assertEqual(history["mixed"]["op"], "rotation_history_mixed")
        self.assertNotIn("product", history["mixed"])
        self.assertEqual(history["mixedNote"]["op"], "rotation_history_mixed")
        self.assertEqual(history["mixedNote"]["product"], "Note")
        for name, request in history.items():
            with self.subTest(name=name):
                result = parse(json.dumps(request))
                self.assertEqual(result["op"], request["op"])
                self.assertEqual(result["collection"], request["collection"])
                if request["op"] == "rotation_history_get":
                    self.assertEqual(result["cursor"], request["cursor"])
                else:
                    self.assertEqual(request["op"], "rotation_history_mixed")
                    self.assertEqual(result.get("product"), request.get("product"))
                    self.assertNotIn("cursor", result)
        invalid = dict(history["point"], cursor=17)
        with self.assertRaises(LibraryError):
            parse(json.dumps(invalid))

    def test_shared_typed_schedule_vectors_use_the_actual_boundary(self):
        for request in self.vectors()["scheduleRequests"].values():
            result = parse(json.dumps(request))
            self.assertEqual(result["op"], request["op"])
            self.assertEqual(result["collection"], request["collection"])
        create = self.vectors()["scheduleRequests"]["create"]
        for choice in (False, True):
            self.assertIs(parse(json.dumps(dict(create, private=choice)))["private"], choice)
        for invalid in (None, 0, 1, "false"):
            with self.subTest(private=invalid), self.assertRaises(LibraryError):
                parse(json.dumps(dict(create, private=invalid)))

    def vectors(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "contracts/spec/test-vectors/connected-rotation-execution-v1.json"
        )
        return json.loads(path.read_text(encoding="utf-8"))

    def test_shared_golden_requests_are_accepted_without_actor_fields(self):
        for name, request in self.vectors()["requests"].items():
            with self.subTest(name=name):
                result = parse(json.dumps(request))
                self.assertEqual(result["op"], request["op"])
                self.assertEqual(result["collection"], request["collection"])

    def test_shared_malformed_mutations_are_refused(self):
        vectors = self.vectors()
        for mutation in vectors["invalidMutations"]:
            request = copy.deepcopy(vectors["requests"][mutation["base"]])
            request.update(mutation["set"])
            with self.subTest(base=mutation["base"], fields=tuple(mutation["set"])):
                with self.assertRaises(LibraryError):
                    parse(json.dumps(request))

    def test_duplicate_members_are_rejected_before_domain_admission(self):
        encoded = json.dumps(self.vectors()["requests"]["execute"])
        duplicate = encoded.replace('"confirmed": false', '"confirmed": false, "confirmed": true')
        with self.assertRaises(LibraryError):
            parse(duplicate)
