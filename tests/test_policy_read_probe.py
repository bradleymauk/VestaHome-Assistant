"""No live paths, credentials or authority caches in policy benchmark tooling."""

import math
import unittest
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain import connected_access
from tools.delete_latency_probe import Fixture
from tools.policy_read_probe import profile_policy


class PolicyReadProbeTests(unittest.TestCase):
    def test_actual_policy_reads_remain_fresh_and_have_bounded_exclusive_counts(self):
        result = profile_policy(128, 3, 2)
        self.assertTrue(result["fresh_policy_verified"])
        self.assertTrue(math.isfinite(result["median_ms"]))
        spans = result["exclusive_profile"]
        self.assertEqual(spans["policy.authority.capture"]["calls"], 4)
        self.assertEqual(spans["policy.authority.verify"]["calls"], 2)
        self.assertEqual(spans["policy.role.read"]["calls"], 4)
        self.assertEqual(spans.get("policy.role.copy", {}).get("calls", 0), 0)
        self.assertEqual(spans.get("policy.role.validation", {}).get("calls", 0), 0)
        self.assertEqual(spans["policy.role.filesystem_checks"]["calls"], 4)
        self.assertEqual(spans["policy.role.row_snapshot"]["calls"], 4)
        self.assertEqual(spans["policy.sql.metadata"]["calls"], 2)
        self.assertEqual(spans["policy.catalog.setup"]["calls"], 2)

    def test_invalid_options_cannot_allocate_a_store(self):
        with patch("tools.policy_read_probe.Fixture", side_effect=AssertionError("Allocated")):
            for options in ((127, 1, 1), (2501, 1, 1), (128, 257, 1), (128, 1, 0), (128, True, 1)):
                with self.assertRaises(ValueError):
                    profile_policy(*options)

    def test_failure_cleans_the_owned_temporary_store(self):
        fixture = Fixture(128)
        directory = fixture.directory
        with (
            patch("tools.policy_read_probe.Fixture", return_value=fixture),
            patch.object(fixture, "request", side_effect=RuntimeError("Synthetic")),
            self.assertRaises(RuntimeError),
        ):
            profile_policy()
        self.assertFalse(directory.exists())

    def test_group_uuid_validation_preserves_the_previous_canonical_contract(self):
        class Derived(str):
            pass

        samples = [
            None,
            1,
            True,
            b"uuid",
            "",
            "not-a-uuid",
            "\x00",
            "😀",
            Derived(str(UUID(int=1))),
        ]
        for number in (0, 1, 2**128 - 1, 0xABCDEF12345678901234567890ABCDEF):
            value = str(UUID(int=number))
            samples.extend(
                (
                    value,
                    value.upper(),
                    value.replace("-", ""),
                    "{" + value + "}",
                    "urn:uuid:" + value,
                    " " + value,
                )
            )
        for value in samples:
            try:
                expected = type(value) is str and str(UUID(value)) == value and UUID(value).int != 0
            except ValueError:
                expected = False
            with self.subTest(kind=type(value)):
                self.assertEqual(connected_access.group_identity(value), expected)
        with patch.object(connected_access, "UUID", wraps=UUID) as parser:
            self.assertTrue(connected_access.group_identity(str(UUID(int=1))))
            self.assertEqual(parser.call_count, 1)
