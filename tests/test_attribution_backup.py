"""Attribution bundles and explicit retired-scope retention in synthetic stores."""

import io
import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome import attribution_retention as retention
from custom_components.vestahome import content_backup as backup
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.content_admin import main
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.native_attribution import SCOPE, receipt
from custom_components.vestahome.native_removals import FILENAME, NativeRemovals
from custom_components.vestahome.user_profiles import UserProfiles
from tests.test_content_backup import ContentCases
from tests.test_user_profiles import seed_profile


class AttributionBackupCases:
    setUp = ContentCases.setUp
    populate = ContentCases.populate

    def actors(self):
        self.populate()
        self.audit = AttributionStore(self.data / backup.ATTRIBUTION_DATABASE)
        self.profiles = UserProfiles(self.data / backup.PROFILES)
        seed_profile(self.profiles, "creator", "Original name")
        seed_profile(self.profiles, "creator", "Current name")
        self.profiles.record("creator", "legacy_action", "legacy-subject")
        current = self.library.validate_startup().collection_id
        self.audit.record(current, (("create", "record:synthetic:1", "creator"),))
        self.audit.record(
            self.history.validate_startup().store_id, (("publish", "capture", "creator"),)
        )
        self.audit.record(
            self.schedules.snapshot()["store_id"],
            (("schedule_creator", "future", "creator"), ("schedule_edit", "receipt", "creator")),
        )
        self.audit.record(SCOPE, (("edit_board", "board:operation", "creator"),))
        self.audit.record(
            "retired-store",
            (
                ("create", "old-revision", "creator"),
                ("delete", "purged-revision", "creator"),
                ("schedule_creator", "retired-schedule", "creator"),
            ),
        )
        NativeRemovals(self.data / FILENAME).prepare(
            "removed-board", receipt("creator", "delete_board")
        )

    def test_version_two_roundtrip_preserves_all_actor_scopes_names_and_legacy_actions(self):
        self.actors()
        expected = backup.backup(self.data, self.destination)
        manifest = json.loads((self.destination / backup.COMPLETE).read_bytes())
        self.assertEqual(manifest["version"], 2)
        self.assertIn(backup.ATTRIBUTION_DATABASE, manifest["stores"])
        identity = backup.restore_backup(self.destination, self.restored)
        backup.activate_restore(self.restored, identity, confirm=True)
        restored = AttributionStore(self.restored / backup.ATTRIBUTION_DATABASE)
        self.assertEqual(restored.snapshot(), expected.attribution)
        profiles = UserProfiles(self.restored / backup.PROFILES)
        self.assertEqual(
            NativeRemovals(self.restored / FILENAME).snapshot(),
            NativeRemovals(self.data / FILENAME).snapshot(),
        )
        self.assertEqual(profiles.resolve_actor("creator"), "VestaHome Assistant")
        self.assertEqual(profiles.resolve("legacy_action", "legacy-subject"), "VestaHome Assistant")
        self.assertEqual(profiles.resolve_actor("restoring-user"), "")
        self.assertEqual(
            restored.resolve(self.schedules.snapshot()["store_id"], "schedule_creator", "future"),
            "creator",
        )
        self.assertTrue((self.restored / backup.RESTORE_HOLD).exists())
        seed_profile(profiles, "creator", "Renamed after restore")
        self.assertEqual(profiles.resolve_actor(restored.snapshot()[0][3]), "VestaHome Assistant")

    def test_profile_only_bundle_does_not_create_actor_store(self):
        profiles = UserProfiles(self.data / backup.PROFILES)
        seed_profile(profiles, "admin", "Synthetic")
        expected = backup.backup(self.data, self.destination)
        self.assertIsNone(expected.attribution)
        self.assertIsNotNone(expected.profiles)
        backup.restore_backup(self.destination, self.restored)
        self.assertFalse((self.restored / backup.ATTRIBUTION_DATABASE).exists())
        self.assertEqual(
            UserProfiles(self.restored / backup.PROFILES).resolve_actor("admin"),
            "VestaHome Assistant",
        )

    def test_corrupt_future_and_unregistered_metadata_refuse_bundle_without_reset(self):
        self.actors()
        marker = self.audit.marker.read_bytes()
        self.audit.marker.unlink()
        with self.assertRaises(backup.BackupError):
            backup.backup(self.data, self.destination)
        self.assertFalse(self.destination.exists())
        self.audit.marker.write_bytes(marker)
        with closing(sqlite3.connect(self.audit.path)) as connection:
            connection.execute("PRAGMA user_version=99")
        original = self.audit.path.read_bytes()
        with self.assertRaises(backup.BackupError):
            backup.backup(self.data, self.destination)
        self.assertEqual(self.audit.path.read_bytes(), original)

    def test_names_change_during_backup_invalidates_incomplete_bundle(self):
        self.actors()

        def changed(_directory, phase):
            if phase == "library.sqlite3":
                seed_profile(self.profiles, "creator", "Concurrent change")

        with patch.object(backup, "_phase", side_effect=changed):
            with self.assertRaises(backup.BackupError):
                backup.backup(self.data, self.destination)
        self.assertFalse((self.destination / backup.COMPLETE).exists())
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(self.destination)

    def test_actor_writes_cannot_commit_between_content_and_metadata_copies(self):
        self.actors()
        attempts = []

        def blocked(_directory, phase):
            if phase == "library.sqlite3":
                attempts.append(phase)
                with self.assertRaises(LibraryStorageError):
                    self.audit.record("concurrent-scope", (("create", "subject", "creator"),))

        with patch.object(backup, "_phase", side_effect=blocked):
            result = backup.backup(self.data, self.destination)
        self.assertTrue(attempts)
        self.assertEqual(result.attribution, self.audit.snapshot())

    def test_retention_requires_verified_archive_and_protects_current_history_and_creators(self):
        self.actors()
        before = self.audit.snapshot()
        plan = retention.plan_retention(self.data)
        self.assertEqual((plan.removable, plan.retained), (2, len(before) - 2))
        self.assertEqual(plan.scopes, ("retired-store",))
        with self.assertRaisesRegex(backup.BackupError, "confirmation_required"):
            retention.apply_retention(self.data, self.destination, plan)
        with self.assertRaises(backup.BackupError):
            retention.apply_retention(self.data, self.destination, plan, confirm=True)
        self.assertEqual(self.audit.snapshot(), before)
        backup.backup(self.data, self.destination)
        self.assertEqual(
            retention.apply_retention(self.data, self.destination, plan, confirm=True), 2
        )
        remaining = self.audit.snapshot()
        self.assertIn(
            ("retired-store", "schedule_creator", "retired-schedule", "creator"), remaining
        )
        self.assertTrue(any(row[0] == SCOPE for row in remaining))
        self.assertEqual(backup.validate_backup(self.destination).attribution, before)
        self.assertEqual(self.profiles.resolve_actor("creator"), "VestaHome Assistant")
        self.assertEqual(retention.plan_retention(self.data).removable, 0)

    def test_changed_plan_or_backup_and_commit_failure_never_prune_evidence(self):
        self.actors()
        backup.backup(self.data, self.destination)
        plan = retention.plan_retention(self.data)
        before = self.audit.snapshot()
        with patch.object(retention, "_before_commit", side_effect=OSError("private fault")):
            with self.assertRaises(backup.BackupError):
                retention.apply_retention(self.data, self.destination, plan, confirm=True)
        self.assertEqual(self.audit.snapshot(), before)
        self.audit.record("retired-store", (("create", "newer", "creator"),))
        with self.assertRaisesRegex(backup.BackupError, "changed"):
            retention.apply_retention(self.data, self.destination, plan, confirm=True)
        fresh = retention.plan_retention(self.data)
        with self.assertRaisesRegex(backup.BackupError, "changed"):
            retention.apply_retention(self.data, self.destination, fresh, confirm=True)
        self.assertEqual(len(self.audit.snapshot()), len(before) + 1)

    def test_offline_cli_requires_stopped_host_fresh_token_and_explicit_confirmation(self):
        self.actors()
        backup.backup(self.data, self.destination)

        def run(*arguments):
            output = io.StringIO()
            with redirect_stdout(output):
                status = main(list(arguments))
            return status, json.loads(output.getvalue())

        review = ("review-attribution", "--directory", str(self.data))
        self.assertEqual(run(*review)[0], 2)
        flags = ("--host-stopped", "--clients-closed")
        status, response = run(*review, *flags)
        self.assertEqual(status, 0)
        self.assertEqual(response["removable"], 2)
        self.assertNotIn("creator", json.dumps(response))
        arguments = (
            "retain-attribution",
            "--directory",
            str(self.data),
            "--bundle",
            str(self.destination),
            "--plan-token",
            response["plan_token"],
            *flags,
        )
        self.assertEqual(run(*arguments)[0], 2)
        status, response = run(*arguments, "--confirm")
        self.assertEqual((status, response["removed"]), (0, 2))

    def test_abrupt_exit_after_actor_copy_never_accepts_partial_bundle_or_restore(self):
        self.actors()
        expected = backup.backup(self.data, self.destination)
        root = Path(__file__).parents[1]
        for mode, source in (("backup", self.data), ("restore", self.destination)):
            target = self.root / ("crash-actors-" + mode)
            child = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    "-W",
                    "error",
                    str(root / "tools/content_restore_child.py"),
                    str(source),
                    str(target),
                    backup.ATTRIBUTION_DATABASE,
                    *(["backup"] if mode == "backup" else []),
                ],
                capture_output=True,
                timeout=20,
                check=False,
            )
            self.assertEqual((child.returncode, child.stdout, child.stderr), (73, b"", b""))
            with self.assertRaises(backup.BackupError):
                backup.validate_backup(target)
            self.assertEqual(backup.validate_backup(self.destination), expected)
            self.assertEqual(self.audit.snapshot(), expected.attribution)


class UserAttributionBackupTests(AttributionBackupCases, unittest.TestCase):
    catalog = False


class CatalogAttributionBackupTests(AttributionBackupCases, unittest.TestCase):
    catalog = True
