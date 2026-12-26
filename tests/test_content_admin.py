"""Offline maintenance arguments/redaction and copied-product rehearsal only."""

import io
import json
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from custom_components.vestahome import content_admin as admin
from custom_components.vestahome import content_backup
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.native_playground_authority import access
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.template_store import TemplateStore
from tests.library_header_fixture import seed_retired_library_header
from tools.rehearse_content_backup import rehearse


class ContentAdminTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-content-admin-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = self.root / "original"
        self.bundle = self.root / "bundle"
        library = InstallationRepository(self.data / "library.sqlite3")
        library.validate_startup()
        history = HistoryInstallation(self.data / "publication.sqlite3")
        history.initialize()
        TemplateStore(library.repository, access(library.repository), lambda: None).initialize()
        ScheduleStore(self.data / "publication.sqlite3", history=history).initialize()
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
            ["restore"],
            ["activate"],
            ["review-schedules"],
            ["resume-schedules"],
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

    def test_operator_refuses_retired_library_schema_before_staging(self):
        retired = self.root / "retired"
        retired_store = retired / "library.sqlite3"
        seed_retired_library_header(self.data / "library.sqlite3", retired_store, 6)
        before = retired_store.read_bytes()
        result = self.run_admin(
            "backup",
            "--directory",
            retired,
            "--destination",
            self.bundle,
            *self.flags,
            success=False,
        )
        self.assertEqual(result["error"], "unsupported_library_schema")
        self.assertFalse(self.bundle.exists())
        rejected = self.run_admin(
            "review-attribution", "--directory", retired, *self.flags, success=False
        )
        self.assertEqual(rejected["error"], "unsupported_library_schema")

        content_backup.backup(self.data, self.bundle)
        _, identity = content_backup._completion(self.bundle)

        def replace_library_and_reseal(directory):
            shutil.copyfile(retired_store, directory / "library.sqlite3")
            seal = directory / content_backup.COMPLETE
            seal.write_bytes(
                content_backup._seal(
                    directory, content_backup._presence(directory), identity, lambda: None
                )
            )

        replace_library_and_reseal(self.bundle)
        result = self.run_admin("validate", "--bundle", self.bundle, success=False)
        self.assertEqual(result["error"], "unsupported_library_schema")
        self.assertEqual(retired_store.read_bytes(), before)

    def test_backup_current_uses_the_same_owner_as_a_fresh_install(self):
        root = self.root / "no-history"
        library = InstallationRepository(root / "library.sqlite3")
        library.validate_startup()
        before = HistoryInstallation(root / "publication.sqlite3").get_playground()
        snapshot = content_backup.backup(root, self.bundle)
        self.assertEqual(snapshot.current, before)
        self.assertEqual(before.revision, 0)
        self.assertFalse((self.bundle / "publication.sqlite3").exists())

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
        self.assertEqual(len(report["checks"]), 7)
        self.assertTrue(all(result["ok"] for result in report["checks"]))
        self.assertIn("custom_components/vestahome/content_admin.py", report["sourceFiles"])
        self.assertIn("custom_components/vestahome/services.yaml", report["sourceFiles"])
        self.assertIn("custom_components/vestahome/frontend/icon.png", report["sourceFiles"])
        self.assertIn("custom_components/vestahome/UNICODE-LICENSE.txt", report["sourceFiles"])
        self.assertTrue(report["checks"][4]["content_verified"])
        self.assertTrue(report["checks"][5]["content_verified"])
