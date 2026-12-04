"""Stopped-host Note migration exercises the real maintenance and Library owners."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from custom_components.vestahome import content_backup
from custom_components.vestahome import note_library_upgrade as upgrade
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_installation import InstallationRepository
from tests.test_connected_library import ConnectedLibraryFixture, live

ROOT = Path(__file__).resolve().parents[1]


class NoteLibraryUpgradeTests(ConnectedLibraryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.workspace = Path(self.enterContext(TemporaryDirectory())) / "stage"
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

    def reopen(self):
        repository = InstallationRepository(self.directory / upgrade.DATABASE, connected_fresh=True)
        repository.validate_startup()
        self.repository = repository.repository
        return self.repository.schema_version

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
