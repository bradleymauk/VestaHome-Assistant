"""Failure probes preserve behavior and exclude private exception content."""

import json
import unittest

from custom_components.vestahome.computer_host import policy_call
from custom_components.vestahome.domain.library import LibraryError
from tests.storage_failure_evidence import failure_record, observe_storage_failures


class StorageFailureEvidenceTests(unittest.TestCase):
    def test_redacted_policy_error_retains_only_numeric_underlying_os_evidence(self):
        from custom_components.vestahome import computer_host

        private = "synthetic-private-token-and-path"

        def failed():
            raise OSError(5, private, private)

        with self.assertRaises(LibraryError) as raised:
            with observe_storage_failures() as records:
                computer_host.policy_call(failed)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["site"], "policy")
        self.assertEqual(records[0]["chain"][-1], dict(kind="os", code=5, native=None))
        self.assertEqual(str(raised.exception), "computer_change_unconfirmed")
        evidence = " ".join(raised.exception.__notes__)
        self.assertIn('"code": 5', evidence)
        self.assertNotIn(private, evidence)
        self.assertIs(computer_host.policy_call, policy_call)

    def test_success_and_expected_failures_leave_no_files_or_new_exception(self):
        from custom_components.vestahome import computer_host

        with observe_storage_failures() as records:
            self.assertEqual(computer_host.policy_call(lambda: 42), 42)
            for _ in range(20):
                with self.assertRaises(LibraryError):
                    computer_host.policy_call(lambda: 1 / 0)
        self.assertEqual(len(records), 16)
        self.assertEqual(json.loads(json.dumps(records)), records)

    def test_exception_context_cycles_are_bounded_without_stringifying_values(self):
        error = ValueError("private context")
        error.__context__ = error
        self.assertEqual(
            failure_record("policy", error),
            dict(site="policy", chain=[dict(kind="rejected", code=None, native=None)]),
        )
