"""Import failure logging never discloses exception or request values."""

import unittest

from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.physical_import_diagnostics import ImportTrace


class ImportDiagnosticsTests(unittest.TestCase):
    def test_closed_reasons_and_unknown_exceptions_omit_payloads(self):
        for error, reason in (
            (LibraryError("physical_import_limit"), "physical_import_limit"),
            (LibraryError("private-unrecognized-value"), "other"),
            (LibraryError([]), "other"),
            (ValueError("private-parser-input"), "other"),
        ):
            with self.subTest(reason=reason):
                trace = ImportTrace(phase="review", retained=True)
                with self.assertLogs(
                    "custom_components.vestahome.physical_import_diagnostics", "WARNING"
                ) as logs:
                    trace.failure(error)
                    trace.failure(error, delivery=True)
                self.assertEqual(len(logs.output), 1)
                self.assertIn(
                    f"phase=review reason={reason} retention_confirmed=True", logs.output[0]
                )
                self.assertNotIn("private", logs.output[0])

    def test_delivery_guard_failure_remains_distinct(self):
        with self.assertLogs(
            "custom_components.vestahome.physical_import_diagnostics", "WARNING"
        ) as logs:
            ImportTrace().failure(LibraryError("connected_policy_changed"), delivery=True)
        self.assertIn("phase=delivery reason=connected_policy_changed", logs.output[0])
