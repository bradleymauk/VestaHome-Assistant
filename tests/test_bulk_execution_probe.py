"""Offline profiling verifies production receipts without credentials or live data."""

import math
import unittest
from unittest.mock import patch

from tools.bulk_execution_probe import COMMANDS, BulkProfile, profile_bulk
from tools.delete_latency_probe import Fixture


class BulkExecutionProbeTests(unittest.TestCase):
    def test_namespace_classification_does_not_include_position_or_category_counts(self):
        profile = BulkProfile()
        self.assertEqual(
            profile.statement_label(
                "SELECT count(*) FROM items i JOIN item_ownership o ON o.id=i.id WHERE i.trashed=0"
            ),
            "board.namespace_count",
        )
        self.assertEqual(
            profile.statement_label("SELECT count(*) FROM items WHERE trashed=? AND rank>?"),
            "board.position_count",
        )
        self.assertEqual(
            profile.statement_label("SELECT count(*) FROM items WHERE category_id=? AND trashed=0"),
            "sql.statement",
        )

    def test_failed_execution_removes_owned_store(self):
        fixture = Fixture(128)
        directory = fixture.directory
        with (
            patch("tools.bulk_execution_probe.Fixture", return_value=fixture),
            patch.object(fixture, "execute", side_effect=RuntimeError("synthetic failure")),
            self.assertRaises(RuntimeError),
        ):
            profile_bulk(128, samples=1, batch=1)
        self.assertFalse(directory.exists())

    def test_invalid_options_do_not_allocate_stores(self):
        with patch("tools.bulk_execution_probe.Fixture", side_effect=AssertionError):
            for count, samples, batch in (
                (127, 1, 1),
                (2501, 1, 1),
                (True, 1, 1),
                (128, 0, 1),
                (128, 1, 65),
            ):
                with self.assertRaises(ValueError):
                    profile_bulk(count, samples, batch)

    def test_real_bulk_receipts_and_exclusive_accounting(self):
        report = profile_bulk(128, samples=1, batch=4)
        self.assertTrue(report["receipt_recovery_verified"])
        self.assertEqual(set(report["commands"]), set(COMMANDS))
        for command in report["commands"].values():
            for elapsed in command["uninstrumented_median_ms"].values():
                self.assertTrue(math.isfinite(elapsed))
                self.assertGreaterEqual(elapsed, 0)
            spans = command["exclusive_profile"]
            for phase in ("prepare", "execute"):
                self.assertEqual(spans[phase + ".other"]["calls"], 1)
                self.assertEqual(spans[phase + ".sql.commit"]["calls"], 1)
                self.assertEqual(spans[phase + ".response.encode"]["calls"], 1)
            self.assertEqual(spans["execute.receipt.persist"]["calls"], 1)
            self.assertGreater(spans["execute.authority.check"]["calls"], 0)
            for span in spans.values():
                self.assertTrue(math.isfinite(span["exclusive_ms"]))
                self.assertGreaterEqual(span["exclusive_ms"], 0)
