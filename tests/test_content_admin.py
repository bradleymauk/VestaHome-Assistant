"""Offline maintenance arguments/redaction and copied-product rehearsal only."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from custom_components.vestahome import content_admin as admin
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.template_store import TemplateStore
from tools.rehearse_content_backup import rehearse


class ContentAdminTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-content-admin-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = self.root / "original"
        self.bundle, self.restored = self.root / "bundle", self.root / "restored"
        InstallationRepository(self.data / "library.sqlite3").validate_startup()
        HistoryInstallation(self.data / "history.sqlite3").initialize()
        TemplateStore(self.data / "templates.sqlite3").initialize()
        ScheduleStore(self.data / "schedules.sqlite3").initialize()
        self.flags = ["--host-stopped", "--clients-closed"]

    def run_admin(self, *arguments, success=True):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = admin.main([str(arg) for arg in arguments])
        self.assertEqual(code, 0 if success else 2)
        self.assertEqual(stderr.getvalue(), "")
        self.assertNotIn(str(self.root), stdout.getvalue())
        result = json.loads(stdout.getvalue())
        self.assertIs(result["ok"], success)
        return result

    def test_stop_declarations_are_required_before_data_access(self):
        for flags in ([], ["--host-stopped"], ["--clients-closed"]):
            with patch.object(admin.content_backup, "backup") as operation:
                result = self.run_admin(
                    "backup",
                    "--directory",
                    self.data,
                    "--destination",
                    self.bundle,
                    *flags,
                    success=False,
                )
            operation.assert_not_called()
            self.assertEqual(result["error"], "content_maintenance_stop_required")

    def test_malformed_arguments_and_unexpected_exceptions_never_echo_private_values(self):
        for arguments in (
            [],
            ["private-sensitive-command"],
            ["validate", "--bundle", str(self.bundle), "--private-sensitive-option"],
            ["validate", "--bundle", str(self.bundle), "--timeout", "private-sensitive-value"],
        ):
            result = self.run_admin(*arguments, success=False)
            self.assertEqual(result["error"], "invalid_content_admin_request")
        with patch.object(
            admin.content_backup, "validate_backup", side_effect=OSError("private-sensitive-path")
        ):
            result = self.run_admin("validate", "--bundle", self.bundle, success=False)
        self.assertEqual(result["error"], "content_maintenance_unavailable")

    def test_whole_offline_workflow_requires_activation_and_separate_schedule_review(self):
        self.run_admin(
            "backup", "--directory", self.data, "--destination", self.bundle, *self.flags
        )
        self.run_admin("validate", "--bundle", self.bundle)
        staged = self.run_admin(
            "restore", "--bundle", self.bundle, "--destination", self.restored, *self.flags
        )
        self.assertTrue(staged["activation_required"])
        result = self.run_admin(
            "activate",
            "--directory",
            self.restored,
            "--bundle-id",
            staged["bundle_id"],
            *self.flags,
            success=False,
        )
        self.assertEqual(result["error"], "content_restore_confirmation_required")
        activated = self.run_admin(
            "activate",
            "--directory",
            self.restored,
            "--bundle-id",
            staged["bundle_id"],
            "--confirm",
            *self.flags,
        )
        self.assertTrue(activated["schedules"]["execution_held"])
        review = self.run_admin("review-schedules", "--directory", self.restored, *self.flags)[
            "schedules"
        ]
        for value in ("01", "-1", "1.0", "private-sensitive-value"):
            result = self.run_admin(
                "resume-schedules",
                "--directory",
                self.restored,
                "--store-id",
                review["store_id"],
                "--generation",
                value,
                "--confirm",
                *self.flags,
                success=False,
            )
            self.assertEqual(result["error"], "invalid_content_admin_request")
        resumed = self.run_admin(
            "resume-schedules",
            "--directory",
            self.restored,
            "--store-id",
            review["store_id"],
            "--generation",
            review["generation"],
            "--confirm",
            *self.flags,
        )
        self.assertFalse(resumed["schedules"]["execution_held"])
        self.assertEqual(
            set(review), {"state", "store_id", "generation", "execution_held", "counts"}
        )
        self.run_admin("validate", "--bundle", self.bundle)

    def test_existing_output_is_not_replaced_by_the_operator_entry_point(self):
        self.bundle.mkdir()
        preserved = self.bundle / "preserved"
        preserved.write_bytes(b"synthetic-only")
        result = self.run_admin(
            "backup",
            "--directory",
            self.data,
            "--destination",
            self.bundle,
            *self.flags,
            success=False,
        )
        self.assertEqual(result["error"], "content_backup_exists")
        self.assertEqual(preserved.read_bytes(), b"synthetic-only")

    def test_copied_product_snapshot_runs_all_operator_steps_without_repository_imports(self):
        report = rehearse()
        self.assertEqual(report["purpose"], "working-tree-rehearsal-not-installable")
        self.assertFalse(report["liveHA"])
        self.assertFalse(report["physicalBoard"])
        self.assertEqual(len(report["sourceSnapshotSha256"]), 64)
        self.assertEqual(len(report["checks"]), 13)
        self.assertEqual(sum(not result["ok"] for result in report["checks"]), 2)
        self.assertIn("custom_components/vestahome/content_admin.py", report["sourceFiles"])
        self.assertIn("custom_components/vestahome/services.yaml", report["sourceFiles"])
        self.assertIn("custom_components/vestahome/frontend/icon.png", report["sourceFiles"])
        self.assertIn("custom_components/vestahome/UNICODE-LICENSE.txt", report["sourceFiles"])
        self.assertTrue(report["checks"][7]["execution_held"])
        self.assertFalse(report["checks"][10]["schedules"]["execution_held"])
