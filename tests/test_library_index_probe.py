"""Candidate index comparisons own their stores and preserve production page output."""

import math
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import benchmark_library_indexes as probe


class LibraryIndexProbeTests(unittest.TestCase):
    def test_invalid_sizes_are_rejected_before_allocating_a_store(self):
        with patch.object(probe, "Fixture") as fixture:
            for value in (True, 0, 31, 2501, "100"):
                with self.assertRaises(ValueError):
                    probe.run_size(value)
            fixture.assert_not_called()

    def test_candidates_preserve_real_page_rows_and_cleanup_their_store(self):
        fixture_type, paths = probe.Fixture, []

        def allocate(size):
            fixture = fixture_type(size)
            paths.append(fixture.directory)
            return fixture

        with patch.object(probe, "Fixture", side_effect=allocate):
            report = probe.run_size(32)
        self.assertEqual(report["boards"], 32)
        self.assertEqual(len(report["cases"]), 12)
        for case in report["cases"].values():
            self.assertTrue(math.isfinite(case["baseline_page_ms"]))
            self.assertTrue(math.isfinite(case["indexed_page_ms"]))
            self.assertTrue(case["baseline_plan"])
            self.assertTrue(case["indexed_plan"])
        self.assertIn("stored_key_sql_ms", report["cases"]["deleted_combined"])
        self.assertTrue(paths)
        self.assertTrue(all(not Path(path).exists() for path in paths))
