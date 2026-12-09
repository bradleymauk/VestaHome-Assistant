"""Stopped-host Note migration exercises the real maintenance and Library owners."""

import json
import shutil
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from custom_components.vestahome import content_backup
from custom_components.vestahome import note_library_upgrade as upgrade
from custom_components.vestahome.connected_library_repository import is_connected_repository
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from tests.test_connected_library import ConnectedLibraryFixture, live

ROOT = Path(__file__).resolve().parents[1]


class NoteLibraryUpgradeTests(ConnectedLibraryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.workspace = Path(self.enterContext(TemporaryDirectory())) / "stage"
        self.startup_backups = self.directory.parent / f".{self.directory.name}-library-upgrades"
        self.addCleanup(shutil.rmtree, self.startup_backups, ignore_errors=True)
        self.board = self.create("alice", "Retained Flagship", private=True)
        args = dict(name="Pending Flagship", category_id=SAVED_CATEGORY_ID, message=self.message)
        self.pending, _ = self.prepare("alice", "create", args)
        self.pending = self.pending["token"]

    def capture_files(self):
        return {name: (self.directory / name).read_bytes() for name in upgrade.MEMBERS}

    def cli(self, command, *options, stopped=True):
        flags = ["--host-stopped", "--clients-closed"] if stopped else []
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-W",
                "error",
                "-m",
                "custom_components.vestahome.content_admin",
                command,
                "--directory",
                str(self.directory),
                "--workspace",
                str(self.workspace),
                *flags,
                *options,
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertFalse(result.stderr)
        self.assertNotIn(str(self.directory), result.stdout)
        return result.returncode, json.loads(result.stdout)

    def apply(self, plan, *, rollback=False):
        return upgrade.cutover(
            self.directory, self.workspace, plan, rollback=rollback, confirm=True
        )

    def reopen(self, *, automatic=False):
        repository = InstallationRepository(
            self.directory / upgrade.DATABASE, connected_fresh=True, upgrade_on_start=automatic
        )
        repository.validate_startup()
        self.repository = repository.repository
        return self.repository.schema_version

    def test_startup_backs_up_and_upgrades_once(self):
        original = self.capture_files()
        generation = int(self.generation())
        self.assertEqual(self.reopen(automatic=True), 10)
        self.assertTrue(is_connected_repository(self.repository))
        self.assert_flagship()
        self.assertEqual(int(self.generation()), generation + 2)
        (prepared,) = self.startup_backups.glob("7-to-9-*")
        self.assertEqual(
            content_backup.validate_backup(prepared / "backup").library.generation, generation
        )
        for name, data in original.items():
            self.assertEqual((prepared / "plan" / "original" / name).read_bytes(), data)
        with patch.object(upgrade, "stage", side_effect=AssertionError("already upgraded")):
            self.assertEqual(self.reopen(automatic=True), 10)
        self.assertEqual(int(self.generation()), generation + 2)

    def test_startup_backup_failure_keeps_original_and_retries(self):
        original = self.capture_files()
        error = content_backup.BackupError("content_backup_unavailable")
        with (
            patch.object(content_backup, "backup", side_effect=error),
            self.assertRaisesRegex(LibraryStorageError, "library_upgrade_failed"),
        ):
            self.reopen(automatic=True)
        self.assertEqual(self.capture_files(), original)
        self.assertEqual(tuple(self.startup_backups.iterdir()), ())
        self.assertEqual(self.reopen(automatic=True), 10)

    def test_startup_resumes_sealed_attempt_after_failed_swap(self):
        original = self.capture_files()

        def fail_before_replace(phase):
            if phase == "cutover_before_replace":
                raise OSError

        with (
            patch.object(upgrade, "_phase", side_effect=fail_before_replace),
            self.assertRaisesRegex(LibraryStorageError, "library_upgrade_failed"),
        ):
            self.reopen(automatic=True)
        self.assertEqual(self.capture_files(), original)
        with patch.object(content_backup, "backup", wraps=content_backup.backup) as backup:
            self.assertEqual(self.reopen(automatic=True), 10)
        self.assertEqual(backup.call_count, 1)
        self.assert_flagship()

    def test_startup_reopens_completed_swap_after_interruption(self):
        generation = int(self.generation())

        def fail_after_replace(phase):
            if phase == "cutover_after_replace":
                raise OSError

        with (
            patch.object(upgrade, "_phase", side_effect=fail_after_replace),
            self.assertRaisesRegex(LibraryStorageError, "library_upgrade_failed"),
        ):
            self.reopen(automatic=True)
        with patch.object(upgrade, "stage", wraps=upgrade.stage) as stage:
            self.assertEqual(self.reopen(automatic=True), 10)
        self.assertEqual(stage.call_count, 1)
        self.assertEqual(int(self.generation()), generation + 2)
        self.assert_flagship()

    def test_v9_receipt_product_is_migrated_without_changing_outcomes(self):
        plan = upgrade.stage(self.directory, self.workspace)["plan_id"]
        self.apply(plan)
        self.reopen()
        db = self.directory / upgrade.DATABASE
        change = dict(
            product="Note",
            command="create",
            generation=self.generation(),
            arguments=dict(
                name="Retained Note",
                category_id=SAVED_CATEGORY_ID,
                message=NoteMessage.blank().to_data(),
            ),
        )
        token = self.request("alice", "prepare", **change)["token"]
        receipt = self.request("alice", "execute", **change, token=token, confirmed=False)
        with sqlite3.connect(db) as connection:
            sequence = connection.execute(
                "SELECT sequence FROM note_library_operations"
            ).fetchone()[0]
            receipts = connection.execute("SELECT * FROM receipts ORDER BY sequence").fetchall()
        connection.close()
        self.assertEqual(self.reopen(automatic=True), 10)
        with sqlite3.connect(db) as connection:
            self.assertEqual(
                connection.execute("SELECT * FROM receipts ORDER BY sequence").fetchall(), receipts
            )
            self.assertEqual(
                connection.execute(
                    "SELECT product FROM connected_operations WHERE sequence=?", (sequence,)
                ).fetchone(),
                ("Note",),
            )
            self.assertIsNone(
                connection.execute(
                    "SELECT 1 FROM sqlite_schema WHERE name='note_library_operations'"
                ).fetchone()
            )
        connection.close()
        self.assertEqual(self.request("alice", "reconcile", product="Note", token=token), receipt)
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            self.request("alice", "reconcile", token=token)
        self.assert_flagship()

    def test_fresh_startup_creates_current_schema_without_backup(self):
        source = self.workspace / upgrade.DATABASE
        repository = InstallationRepository(source, connected_fresh=True, upgrade_on_start=True)
        with patch.object(content_backup, "backup", side_effect=AssertionError("fresh store")):
            self.assertEqual(repository.validate_startup().generation, 0)
        self.assertEqual(repository.repository.schema_version, 10)

    def assert_flagship(self):
        self.assertEqual(self.request("alice", "get", identity=self.board["id"]), self.board)
        self.assertIsNone(self.request("alice", "reconcile", token=self.pending))
        with self.assertRaises(LibraryError):
            self.request("bob", "reconcile", token=self.pending)

    def test_cli_stages_exact_roles_cutover_and_rolls_back(self):
        original = self.capture_files()
        code, response = self.cli("stage-note-library", stopped=False)
        self.assertEqual((code, response["error"]), (2, "content_maintenance_stop_required"))
        code, staged = self.cli("stage-note-library")
        self.assertEqual(code, 0, staged)
        self.assertEqual(self.capture_files(), original)
        plan = staged["plan_id"]
        arguments = ["--plan-id", plan]
        code, response = self.cli("upgrade-note-library", *arguments)
        self.assertEqual(
            (code, response["error"]), (2, "note_library_upgrade_confirmation_required")
        )
        code, response = self.cli("upgrade-note-library", *arguments, "--confirm")
        self.assertEqual((code, response["result"]), (0, "note_library_upgraded"))
        self.assertEqual(self.reopen(), 9)
        self.assert_flagship()
        for name in upgrade.ROLES:
            self.assertEqual((self.directory / name).read_bytes(), original[name])
        self.assertEqual(self.apply(plan)["result"], "note_library_cutover_already_applied")
        code, response = self.cli("rollback-note-library", *arguments, "--confirm")
        self.assertEqual((code, response["result"]), (0, "note_library_rolled_back"))
        self.assertEqual(self.capture_files(), original)
        self.assertEqual(self.reopen(), 7)
        self.assert_flagship()

    def test_incomplete_workspace_cannot_cut_over(self):
        original = self.capture_files()
        with (
            patch.object(upgrade, "_phase", side_effect=OSError),
            self.assertRaises(content_backup.BackupError),
        ):
            upgrade.stage(self.directory, self.workspace)
        self.assertFalse((self.workspace / upgrade.MANIFEST).exists())
        with self.assertRaises(content_backup.BackupError):
            self.apply("0" * 64)
        self.assertEqual(self.capture_files(), original)
        self.assertEqual(self.reopen(), 7)
        self.assert_flagship()

    def test_reservation_without_generation_change_forbids_rollback(self):
        plan = upgrade.stage(self.directory, self.workspace)["plan_id"]
        self.apply(plan)
        self.reopen()
        before = self.generation()
        self.prepare(
            "alice",
            "create",
            dict(name="New pending Flagship", category_id=SAVED_CATEGORY_ID, message=self.message),
        )
        self.assertEqual(self.generation(), before)
        with self.assertRaisesRegex(LibraryError, "note_library_upgrade_changed"):
            self.apply(plan, rollback=True)
        self.assertEqual(self.reopen(), 9)

    def test_newer_content_forbids_rollback(self):
        plan = upgrade.stage(self.directory, self.workspace)["plan_id"]
        self.apply(plan)
        self.reopen()
        self.create("alice", "After upgrade")
        current = self.capture_files()
        with self.assertRaisesRegex(LibraryError, "note_library_upgrade_changed"):
            self.apply(plan, rollback=True)
        self.assertEqual(self.capture_files(), current)

    def test_cutover_rejects_source_role_change_and_tampering(self):
        plan = upgrade.stage(self.directory, self.workspace)["plan_id"]
        roles = self.roles.read()
        self.roles.set_approval(roles["revision"], "bob", False, before_commit=live)
        current = self.capture_files()
        with self.assertRaisesRegex(LibraryError, "note_library_upgrade_changed"):
            self.apply(plan)
        self.assertEqual(self.capture_files(), current)
        target = self.workspace / "candidate" / upgrade.ROLES[1]
        target.write_bytes(b"foreign marker")
        with self.assertRaises(LibraryError):
            self.apply(plan)
        self.assertEqual(self.reopen(), 7)
        self.assert_flagship()

    def test_os_replace_failure_leaves_original_and_roles_usable(self):
        original = self.capture_files()
        plan = upgrade.stage(self.directory, self.workspace)["plan_id"]
        with (
            patch.object(upgrade.os, "replace", side_effect=PermissionError),
            self.assertRaises(content_backup.BackupError),
        ):
            self.apply(plan)
        self.assertEqual(self.capture_files(), original)
        self.assertEqual(self.reopen(), 7)
        self.assert_flagship()
        self.assertEqual(self.apply(plan)["schema_version"], 9)

    def test_abrupt_exit_before_and_after_replace_is_retryable(self):
        original = self.capture_files()
        plan = upgrade.stage(self.directory, self.workspace)["plan_id"]
        script = """
import os, sys
from custom_components.vestahome import note_library_upgrade
directory, workspace, plan, boundary = sys.argv[1:]
def interrupt(phase):
    if phase == boundary:
        os._exit(91)
note_library_upgrade._phase = interrupt
note_library_upgrade.cutover(directory, workspace, plan, confirm=True)
"""
        for boundary in ("cutover_before_replace", "cutover_after_replace"):
            with self.subTest(boundary=boundary):
                result = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-c",
                        script,
                        str(self.directory),
                        str(self.workspace),
                        plan,
                        boundary,
                    ],
                    cwd=ROOT,
                    timeout=30,
                    check=False,
                    capture_output=True,
                )
                self.assertEqual(result.returncode, 91, result.stderr)
                before = boundary == "cutover_before_replace"
                if before:
                    self.assertEqual(self.capture_files(), original)
                self.assertEqual(self.reopen(), 7 if before else 9)
                self.assert_flagship()
        self.assertEqual(self.apply(plan)["result"], "note_library_cutover_already_applied")
        self.apply(plan, rollback=True)
        self.assertEqual(self.capture_files(), original)
