"""Small installed-scale coverage and the required offline gate contract."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from tools import connected_storage_probe as probe
from tools import validate_library_storage as gate
from tools.validate import ROOT, parse_workflow


class ConnectedStorageProbeTests(unittest.TestCase):
    def test_fixture_measurements_and_reports_are_content_free(self):
        for product in probe.PRODUCTS:
            with self.subTest(product=product):
                fixture = probe.StorageFixture(100, product)
                self.addCleanup(fixture.close)
                result = probe.scale(fixture)
                self.assertEqual(
                    (result["product"], result["boards"], result["deleted"]), (product, 100, 20)
                )
                self.assertEqual(result["receipt_rows"], 256)
                self.assertGreater(result["database_bytes"], 0)
                self.assertLess(result["startup_traced"]["python_peak_bytes"], 16 * probe.MIB)
                output = io.StringIO()
                with redirect_stdout(output):
                    probe.report(result)
                self.assertEqual(json.loads(output.getvalue()), result)
                for private in (
                    "Synthetic",
                    "library.sqlite3",
                    str(fixture.directory),
                    "token",
                    "bits",
                ):
                    self.assertNotIn(private, output.getvalue())

    def test_reorder_uses_the_same_permission_and_generation_for_both_products(self):
        for product in probe.PRODUCTS:
            with self.subTest(product=product):
                fixture = probe.StorageFixture(100, product, concentrated=True)
                self.addCleanup(fixture.close)
                before = fixture.request("policy")["generation"]
                admin = fixture.actor
                fixture.actor = ServerActor("probe", "synthetic", "synthetic")
                intent = fixture.intent(
                    "reorder_items",
                    dict(category_id=SAVED_CATEGORY_ID, identities=fixture.ids, generation=before),
                )
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    fixture.request("prepare", **intent)
                fixture.actor = admin
                self.assertEqual(fixture.request("policy")["generation"], before)
                result = probe.ordering_scale(fixture)
                self.assertEqual((result["product"], result["ordering_boards"]), (product, 100))

    def test_ci_requires_the_current_gate_in_both_foundation_lanes(self):
        workflow = ROOT / ".github/workflows/validation.yml"
        job = parse_workflow(workflow.read_text(encoding="utf-8"))["jobs"]["library-scale"]
        self.assertEqual(set(job["strategy"]["matrix"]["os"]), {"ubuntu-24.04", "windows-2025"})
        self.assertIn(
            "python -B -W error tools/validate_library_storage.py",
            [step.get("run") for step in job["steps"]],
        )
        self.assertEqual(probe.SIZES, (1000, 2000, 2500))

    def test_required_gate_runs_each_product_at_every_size_and_releases_stores(self):
        with (
            patch.object(gate, "check_toolchain"),
            patch.object(gate.sys, "addaudithook") as audit,
            patch.object(gate, "StorageFixture") as fixture,
            patch.object(gate, "scale", return_value={}) as browse,
            patch.object(gate, "ordering_scale", return_value={}) as reorder,
            patch.object(gate, "report") as report,
            redirect_stdout(io.StringIO()),
        ):
            gate.main()
        audit.assert_called_once_with(gate.deny_network)
        self.assertEqual(
            [(call.args, call.kwargs) for call in fixture.call_args_list],
            [
                ((count, product), {"concentrated": ordering})
                for count in probe.SIZES
                for product in probe.PRODUCTS
                for ordering in (False, True)
            ],
        )
        self.assertEqual(browse.call_count, 6)
        self.assertEqual(reorder.call_count, 6)
        self.assertEqual(report.call_count, 12)
        self.assertEqual(fixture.return_value.close.call_count, 12)

    def test_measurement_stops_tracing_on_failure(self):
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
