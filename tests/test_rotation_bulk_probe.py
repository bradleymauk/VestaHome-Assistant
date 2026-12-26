"""Bounded sequential profiler owns only synthetic disposable SQLite stores."""

import math
import unittest
from unittest.mock import patch

from tools import rotation_bulk_probe
from tools.delete_latency_probe import Fixture


class RotationBulkProbeTests(unittest.TestCase):
    def test_invalid_selection_sizes_cannot_allocate_stores(self):
        with patch.object(rotation_bulk_probe, "Fixture", side_effect=AssertionError):
            for args in ((399, 64), (2501, 64), (400, 201), (400, True), (400, 0), (400, 64, 0)):
                with self.assertRaises(ValueError):
                    rotation_bulk_probe.profile_rotation_batches(*args)

    def test_real_sequential_boundary_recovers_every_original_and_retains_strict_reads(self):
        report = rotation_bulk_probe.profile_rotation_batches(400, 65, samples=1)
        self.assertEqual(report["transactions_per_sequence"], 2)
        self.assertTrue(report["original_recovery_verified"])
        for action, command in report["commands"].items():
            for elapsed in command["uninstrumented_median_ms"].values():
                self.assertTrue(math.isfinite(elapsed))
                self.assertGreaterEqual(elapsed, 0)
            stages = command["exclusive_profile"]
            self.assertEqual(stages["execute.other"]["calls"], 2)
            self.assertEqual(stages["execute.sql.commit"]["calls"], 2)
            self.assertEqual(stages["execute.receipt.persist"]["calls"], 2)
            self.assertNotIn("prepare.rotation.from_json", stages)
            self.assertNotIn("execute.rotation.from_json", stages)
            self.assertNotIn("execute.rotation.encode", stages)
            self.assertNotIn("execute.rotation.definition_read", stages)
            self.assertNotIn("execute.rotation.definition_write", stages)
            # Each batch reads authority, editable rows and its committed delta.
            # A restore can additionally check each original name for occupation.
            self.assertLessEqual(
                stages["execute.rotation.read"]["calls"],
                3 * report["transactions_per_sequence"] + (65 if "restore" in action else 0),
            )
            self.assertEqual(stages["execute.rotation.update"]["calls"], 65)
            self.assertNotIn("execute.rotation.sources.delete", stages)
            self.assertNotIn("execute.rotation.tags.delete", stages)

    def test_failed_execute_cleans_up_the_owned_store(self):
        fixture = Fixture(400)
        directory = fixture.directory
        with (
            patch.object(rotation_bulk_probe, "Fixture", return_value=fixture),
            patch.object(fixture, "execute", side_effect=RuntimeError("Synthetic failure")),
            self.assertRaises(RuntimeError),
        ):
            rotation_bulk_probe.profile_rotation_batches(400, 64, samples=1)
        self.assertFalse(directory.exists())
