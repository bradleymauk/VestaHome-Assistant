"""Catalog maintenance CLI metadata, explicit declarations and redacted errors."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from test_catalog_upgrade import UpgradeFixture

from custom_components.vestahome import content_admin as admin


class CatalogUpgradeAdminTests(UpgradeFixture, unittest.TestCase):
    def run_cli(self, *arguments, ok=True):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = admin.main([str(value) for value in arguments])
        value = json.loads(stdout.getvalue())
        self.assertEqual((status, value["ok"], stderr.getvalue()), (0 if ok else 2, ok, ""))
        return value

    def test_inspect_upgrade_and_inverse_are_explicit_and_metadata_only(self):
        path = self.legacy()
        inspected = self.run_cli("inspect-catalog", "--database", path)
        self.assertEqual(
            set(inspected), {"ok", "result", "schema_version", "collection_id", "generation"}
        )
        self.assertEqual(inspected["schema_version"], 5)
        flags = [
            "--database",
            path,
            "--backup",
            self.backup,
            "--collection-id",
            self.pins[0],
            "--host-stopped",
            "--clients-closed",
            "--confirm",
        ]
        upgraded = self.run_cli("upgrade-catalog", *flags, "--generation", self.pins[1])
        self.assertEqual(upgraded["result"], "catalog_upgraded")
        self.assertEqual(
            self.run_cli("upgrade-catalog", *flags, "--generation", self.pins[1])["result"],
            "catalog_already_upgraded",
        )
        self.assertEqual(
            self.run_cli("rollback-catalog", *flags, "--generation", upgraded["generation"])[
                "result"
            ],
            "catalog_rolled_back",
        )
        self.assertEqual(self.rows(path), self.before)

    def test_missing_declarations_confirmation_bad_counters_and_errors_do_not_expose_arguments(
        self,
    ):
        path = self.legacy()
        args = [
            "upgrade-catalog",
            "--database",
            path,
            "--backup",
            self.backup,
            "--collection-id",
            self.pins[0],
            "--generation",
            self.pins[1],
        ]
        for flags, error in (
            ([], "content_maintenance_stop_required"),
            (["--host-stopped", "--clients-closed"], "catalog_maintenance_confirmation_required"),
        ):
            with patch(
                "custom_components.vestahome.library_catalog_upgrade._paths",
                side_effect=AssertionError("No data access"),
            ):
                result = self.run_cli(*args, *flags, ok=False)
            self.assertEqual(result["error"], error)
        for generation in ("01", "-1", "1.0", "9223372036854775808", "private-value"):
            result = self.run_cli(
                *args[:-1], generation, "--host-stopped", "--clients-closed", "--confirm", ok=False
            )
            self.assertEqual(result["error"], "invalid_catalog_upgrade_request")
        result = self.run_cli("inspect-catalog", "--database", "private-relative-path", ok=False)
        self.assertNotIn("private", json.dumps(result))
        with patch.object(admin, "inspect_catalog", side_effect=OSError("private-sensitive-path")):
            result = self.run_cli("inspect-catalog", "--database", path, ok=False)
        self.assertEqual(result["error"], "content_maintenance_unavailable")
        self.assertFalse(self.backup.exists())
