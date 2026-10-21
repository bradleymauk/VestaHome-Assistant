"""Small correctness/privacy cases; required large catalog probes run separately."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import catalog_storage_probe as probe
from tools import validate_library_storage as gate
from tools.library_storage_probe import report


class CatalogProbeTests(unittest.TestCase):
    def test_combined_small_probe_counts_bounds_and_content_free_report(self):
        with tempfile.TemporaryDirectory(prefix="vestahome-catalog-probe-") as directory:
            result = probe.scale(Path(directory) / "catalog.sqlite3", 100)
        self.assertEqual(
            (result["combined_items"], result["user_items"], result["originals"]), (100, 70, 30)
        )
        for key in ("user_first_page", "user_counts", "user_walk"):
            self.assertIn(key, result)
        output = io.StringIO()
        with redirect_stdout(output):
            report(result)
        self.assertEqual(json.loads(output.getvalue()), result)
        for private in (directory, "Candle", "library.sqlite3", "bits", "token"):
            self.assertNotIn(private, output.getvalue())

    def test_mixed_order_small_probe_and_size_policy(self):
        with tempfile.TemporaryDirectory(prefix="vestahome-catalog-probe-") as directory:
            self.assertEqual(
                probe.ordering_scale(Path(directory) / "catalog.sqlite3", 100)[
                    "combined_ordering_items"
                ],
                100,
            )
            for count in (True, 0, 5001):
                with self.assertRaises(ValueError):
                    probe.seed(Path(directory) / "unused.sqlite3", count)

    def test_required_gate_runs_user_and_catalog_families_at_every_selected_size(self):
        with (
            patch.object(gate, "check_toolchain"),
            patch.object(gate.sys, "addaudithook") as audit,
            patch.object(gate, "scale", return_value={}) as user,
            patch.object(gate, "ordering_scale", return_value={}) as user_order,
            patch.object(gate.catalog_storage_probe, "scale", return_value={}) as catalog,
            patch.object(
                gate.catalog_storage_probe, "ordering_scale", return_value={}
            ) as catalog_order,
            patch.object(gate, "report") as report_result,
            redirect_stdout(io.StringIO()),
        ):
            gate.main()
        audit.assert_called_once_with(gate.deny_network)
        for operation in (user, user_order, catalog, catalog_order):
            self.assertEqual(
                [call.args[1] for call in operation.call_args_list], [1000, 2000, 2500]
            )
        self.assertEqual(report_result.call_count, 12)
