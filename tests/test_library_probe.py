"""Probe correctness on a small synthetic fixture; large sizes have their own gate."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import library_storage_probe as probe
from tools.validate import ROOT, parse_workflow


class LibraryProbeTests(unittest.TestCase):
    def test_fixture_measurement_and_exact_walk_are_bounded_and_content_free(self):
        with tempfile.TemporaryDirectory(prefix="vestahome-library-probe-") as directory:
            result = probe.scale(Path(directory) / "library.sqlite3", 100)
        self.assertEqual(result["items"], 100)
        self.assertEqual(result["deleted_items"], 20)
        self.assertEqual(result["receipt_rows"], 256)
        self.assertGreater(result["database_bytes"], 0)
        self.assertLess(result["startup_traced"]["python_peak_bytes"], 16 * probe.MIB)
        output = io.StringIO()
        with redirect_stdout(output):
            probe.report(result)
        self.assertEqual(json.loads(output.getvalue()), result)
        for private in (
            "Fixture category",
            "Measurement command",
            "library.sqlite3",
            directory,
            "token",
            "bits",
        ):
            self.assertNotIn(private, output.getvalue())

    def test_ci_requires_the_same_isolated_scale_gate_in_both_foundation_lanes(self):
        jobs = parse_workflow(
            (ROOT / ".github/workflows/validation.yml").read_text(encoding="utf-8")
        )["jobs"]
        job = jobs["offline-foundation"]
        self.assertEqual(set(job["strategy"]["matrix"]["os"]), {"ubuntu-24.04", "windows-2025"})
        self.assertIn(
            "python -B -W error tools/validate_library_storage.py",
            [step.get("run") for step in job["steps"]],
        )
        self.assertEqual(probe.SIZES, (1000, 10000, 50000))

    def test_measurement_stops_tracing_on_failed_operation(self):
        with (
            patch.object(probe.tracemalloc, "start") as start,
            patch.object(probe.tracemalloc, "stop") as stop,
        ):

            def fail():
                raise ValueError("synthetic failure")

            with self.assertRaises(ValueError):
                probe.measured(fail, memory=True)
        start.assert_called_once_with(1)
        stop.assert_called_once_with()
