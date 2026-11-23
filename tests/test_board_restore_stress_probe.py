"""Collision benchmark uses real admitted restores and owns all fixture paths."""

import math
import unittest
from unittest.mock import patch

from tools.board_restore_stress_probe import SCENARIOS, profile_restore
from tools.delete_latency_probe import Fixture


class BoardRestoreStressProbeTests(unittest.TestCase):
    def test_options_are_bounded_before_store_allocation(self):
        with patch("tools.board_restore_stress_probe.Fixture", side_effect=AssertionError):
            for count, scenario, samples, batch in (
                (127, "duplicates", 1, 4),
                (128, "unknown", 1, 4),
                (128, "duplicates", 0, 4),
                (128, "duplicates", 1, 65),
            ):
                with self.assertRaises(ValueError):
                    profile_restore(count, scenario, samples, batch)

    def test_each_scenario_verifies_originals_privacy_and_fallback(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                report = profile_restore(128, scenario, samples=1, batch=4)
                self.assertTrue(report["originals_verified"])
                self.assertEqual(report["fallback_expected"], scenario == "linked-original")
                self.assertGreater(report["private_targets"], 0)
                if scenario == "mixed-owners":
                    self.assertEqual(report["private_targets"], 2)
                for value in report["median_ms"].values():
                    self.assertTrue(math.isfinite(value))
                self.assertEqual(report["exclusive_profile"]["execute.other"]["calls"], 1)
                self.assertEqual(report["exclusive_profile"]["execute.sql.commit"]["calls"], 1)

    def test_failure_cleans_owned_fixture(self):
        fixture = Fixture(128)
        directory = fixture.directory
        with (
            patch("tools.board_restore_stress_probe.Fixture", return_value=fixture),
            patch(
                "tools.board_restore_stress_probe.stage",
                side_effect=RuntimeError("synthetic failure"),
            ),
            self.assertRaises(RuntimeError),
        ):
            profile_restore(128, "duplicates", samples=1, batch=4)
        self.assertFalse(directory.exists())
