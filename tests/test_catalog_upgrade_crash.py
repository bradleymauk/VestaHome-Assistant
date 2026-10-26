"""Crash/reopen/retry maintenance and committed-WAL backup in disposable stores."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from test_catalog_upgrade import UpgradeFixture

from custom_components.vestahome import library_catalog_upgrade as upgrade
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import LibraryDatabase

ROOT = Path(__file__).resolve().parents[1]


class CatalogUpgradeCrashTests(UpgradeFixture, unittest.TestCase):
    def child(self, path, phase, *, rollback=False):
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=str(self.root), TMP=str(self.root))
        request = {
            "collection_id": self.pins[0],
            "generation": self.pins[1] + int(rollback),
            "rollback": rollback,
            "host_stopped": True,
            "clients_closed": True,
            "confirm": True,
        }
        child = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-W",
                "error",
                str(ROOT / "tools/catalog_upgrade_child.py"),
                str(path),
                str(self.backup),
                phase,
            ],
            input=json.dumps(request).encode("ascii"),
            capture_output=True,
            timeout=30,
            env=environment,
            cwd=ROOT,
        )
        self.assertEqual(child.returncode, 73, child.stderr.decode("utf-8"))
        self.assertEqual((child.stdout, child.stderr), (b"", b""))

    def test_upgrade_abrupt_exit_reopens_original_or_complete_upgrade_and_retries_once(self):
        for phase in (
            "backup_verified",
            "upgrade_ddl",
            "upgrade_before_commit",
            "upgrade_after_commit",
        ):
            with self.subTest(phase=phase):
                path = self.legacy()
                self.child(path, phase)
                result = self.change(path)
                self.assertEqual(
                    result["result"],
                    "catalog_already_upgraded"
                    if phase.endswith("after_commit")
                    else "catalog_upgraded",
                )
                self.assertEqual(int(result["generation"]), self.pins[1] + 1)
                self.assertEqual(self.rows(self.backup), self.before)
                self.assertEqual(self.change(path)["result"], "catalog_already_upgraded")
                self.assertEqual(self.change(path, rollback=True)["schema_version"], 5)
                self.assertEqual(self.rows(path), self.before)
                # Keep each subcase's immutable backup, never delete/overwrite it.
                self.backup.rename(self.root / (path.stem + "-completed-backup.sqlite3"))

    def test_inverse_abrupt_exit_reopens_original_or_complete_upgrade_without_data_loss(self):
        for phase in ("rollback_ddl", "rollback_before_commit", "rollback_after_commit"):
            with self.subTest(phase=phase):
                path = self.legacy()
                self.change(path)
                self.child(path, phase, rollback=True)
                result = self.change(path, rollback=True)
                self.assertEqual(
                    result["result"],
                    "catalog_original_retained"
                    if phase.endswith("after_commit")
                    else "catalog_rolled_back",
                )
                self.assertEqual(self.rows(path), self.before)
                self.assertEqual(self.rows(self.backup), self.before)
                self.backup.rename(self.root / (path.stem + "-completed-backup.sqlite3"))

    def test_backup_includes_committed_uncheckpointed_wal_and_inverse_preserves_it(self):
        path = self.legacy()
        self.child(path, "wal")
        self.assertTrue(Path(str(path) + "-wal").exists())
        review = upgrade.inspect_catalog(path)
        self.pins = (review["collection_id"], int(review["generation"]))
        self.before = self.rows(path)
        self.assertEqual(self.change(path)["schema_version"], 6)
        self.assertEqual(self.rows(self.backup), self.before)
        self.assertEqual(LibraryDatabase(path).header_version(), 6)
        CatalogRepository(path, self.text).validate_startup()
        self.change(path, rollback=True)
        self.assertEqual(self.rows(path), self.before)
