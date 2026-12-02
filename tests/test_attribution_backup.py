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
from uuid import uuid4

from custom_components.vestahome import attribution_retention as retention
from custom_components.vestahome import content_backup as backup
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.author_presentation import present
from custom_components.vestahome.content_admin import main
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_receipts import RECEIPT_WINDOW
from custom_components.vestahome.native_attribution import SCOPE, receipt
from custom_components.vestahome.native_removals import FILENAME, NativeRemovals
from custom_components.vestahome.user_profiles import UserProfiles
from tests.test_content_backup import ContentCases
from tests.test_history_repository import capture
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

    def test_retention_removes_only_expired_and_superseded_current_moves(self):
        self.actors()
        identity = self.result.references[0][0]
        collection = self.token.collection_id
        create = ("add_category", "Move destination")
        destination = self.library.execute(self.library.prepare(*create), *create).references[0][0]

        def move(category):
            revision = self.library.get(identity).revision
            args = ("move", identity, revision, category)
            token = self.library.prepare(*args)
            result = self.library.execute(token, *args)
            # Emulate the two stamps written by older builds.
            moved_identity, moved_revision = result.references[0]
            self.audit.record(
                collection,
                (
                    ("move", token.nonce, "creator"),
                    ("move", f"record:{moved_identity}:{moved_revision}", "creator"),
                ),
            )
            return token, result

        original_category = self.library.get(identity).category_id
        expired, _ = move(destination)
        retained, result = move(original_category)
        current, latest = move(destination)
        reserved = None
        # Expire just the first move. Later receipts continue to protect an
        # older revision and the current revision, plus an unresolved nonce.
        for _ in range(RECEIPT_WINDOW - 2):
            reserved = self.library.prepare(
                "move", identity, latest.references[0][1], original_category
            )
        self.audit.record(collection, (("move", reserved.nonce, "creator"),))
        self.audit.record(collection, (("move", "record:unrecognized:2", "creator"),))
        before = self.audit.snapshot()
        backup.backup(self.data, self.destination)
        plan = retention.plan_retention(self.data)
        self.assertEqual(plan.removable, 4)
        self.assertEqual(
            retention.apply_retention(self.data, self.destination, plan, confirm=True), 4
        )
        self.assertIsNone(self.audit.resolve(collection, "move", expired.nonce))
        self.assertIsNone(self.audit.resolve(collection, "move", f"record:{identity}:2"))
        for token, outcome in ((retained, result), (current, latest)):
            self.assertEqual(self.library.reconcile(token), outcome)
            self.assertEqual(self.audit.resolve(collection, "move", token.nonce), "creator")
            revision = outcome.references[0][1]
            self.assertEqual(
                self.audit.resolve(collection, "move", f"record:{identity}:{revision}"), "creator"
            )
        self.assertIsNone(self.library.reconcile(reserved))
        self.assertEqual(self.audit.resolve(collection, "move", reserved.nonce), "creator")
        self.assertEqual(self.audit.resolve(collection, "move", "record:unrecognized:2"), "creator")
        self.assertEqual(backup.validate_backup(self.destination).attribution, before)
        self.assertEqual(retention.plan_retention(self.data).removable, 0)

    def test_organization_retention_keeps_restore_author_receipts_and_unknown_revisions(self):
        self.actors()
        collection = self.token.collection_id

        def execute(*args):
            token = self.library.prepare(*args)
            return token, self.library.execute(token, *args)

        category_token, folder = execute("add_category", "Audit destination")
        category, category_revision = folder.references[0]
        identity, revision = self.result.references[0]
        move_token, moved = execute("move", identity, revision, category)
        move_revision = moved.references[0][1]
        _, deleted = execute("delete", identity, move_revision)
        purged_token, _ = execute("purge", identity, deleted.references[0][1])

        for _ in range(RECEIPT_WINDOW):
            self.library.prepare("add_category", "Synthetic reservation")
        retained_token, retained_folder = execute("add_category", "Retained category")
        retained_id, retained_revision = retained_folder.references[0]
        arguments = dict(
            name="Recoverable Board",
            category_id=category,
            message=LogicalMessage.blank(),
        )
        restore_token = self.library.prepare("create", **arguments)
        restore_source = self.library.execute(restore_token, "create", **arguments)
        recoverable, original_revision = restore_source.references[0]
        _, trashed = execute("delete", recoverable, original_revision)
        removable = (
            ("move", move_token.nonce),
            ("move", f"record:{identity}:{move_revision}"),
            ("add_category", category_token.nonce),
            ("add_category", f"record:{category}:{category_revision}"),
            ("reorder_categories", str(uuid4())),
            ("reorder_items", str(uuid4())),
            ("purge", purged_token.nonce),
            ("create", f"record:{identity}:{revision}"),
        )
        protected = (
            ("add_category", retained_token.nonce),
            ("add_category", f"record:{retained_id}:{retained_revision}"),
            ("create", f"record:{recoverable}:{original_revision}"),
            ("move", f"record:{uuid4()}:2"),
            ("move", f"record:{identity}:999"),
            ("create", f"record:{identity}:999"),
            ("create", f"record:{uuid4()}:1"),
            ("purge", retained_token.nonce),
            ("reorder_items", f"record:{recoverable}:{original_revision}"),
        )
        self.audit.record(
            collection,
            tuple((action, subject, "creator") for action, subject in removable + protected),
        )
        before = self.audit.snapshot()
        plan = retention.plan_retention(self.data)
        self.assertEqual({key[1:] for key in plan.keys if key[0] == collection}, set(removable))
        self.assertEqual(plan.purged_library, 2)
        backup.backup(self.data, self.destination)
        self.assertEqual(
            retention.apply_retention(self.data, self.destination, plan, confirm=True),
            plan.removable,
        )
        for action, subject in protected:
            self.assertEqual(self.audit.resolve(collection, action, subject), "creator")
        self.assertEqual(self.library.reconcile(retained_token), retained_folder)
        _, restored = execute("restore", recoverable, trashed.references[0][1])
        self.assertEqual(restored.references[0][0], recoverable)
        self.assertEqual(backup.validate_backup(self.destination).attribution, before)

    def test_expired_history_review_retires_19_publishers_and_preserves_original_deletion(self):
        self.actors()
        history = self.history.repository
        state, rows = history.list_metadata()
        retained = rows[0].identity
        deleted = capture()
        state = history.append(deleted, PublishStatus.ACKNOWLEDGED, state.revision)
        operation = str(uuid4())
        before_delete = state.revision
        target = (deleted.summary.identity,)
        receipt = history.delete(state.store_id, before_delete, operation, target)
        state, rows = history.list_metadata()
        removed = (*target, *(str(uuid4()) for _ in range(18)))
        protected = (
            ("publish", retained, "creator"),
            ("publish", "unfamiliar-subject", "creator"),
            ("history_saver", removed[0] + ":2026-10-18T10:00:00Z", "creator"),
        )
        self.audit.record(
            state.store_id,
            (*protected, *(("publish", subject, "creator") for subject in removed)),
        )
        before = self.audit.snapshot()
        plan = retention.plan_retention(self.data)
        self.assertEqual({key[2] for key in plan.keys if key[0] == state.store_id}, set(removed))
        self.assertEqual(plan.expired_history, 19)
        backup.backup(self.data, self.destination)
        self.assertEqual(
            retention.apply_retention(self.data, self.destination, plan, confirm=True),
            plan.removable,
        )
        for action, subject, actor in protected:
            self.assertEqual(self.audit.resolve(state.store_id, action, subject), actor)
        self.assertEqual(history.list_metadata(), (state, rows))
        self.assertEqual(history.delete(state.store_id, before_delete, operation, target), receipt)
        self.assertEqual(backup.validate_backup(self.destination).attribution, before)
        self.assertEqual(retention.plan_retention(self.data).removable, 0)

    def test_expired_operation_cleanup_preserves_visible_author_and_original_outcomes(self):
        self.actors()
        collection = self.token.collection_id
        item, revision = self.result.references[0]
        old = self.token
        for _ in range(RECEIPT_WINDOW):
            self.library.prepare("add_category", "Synthetic reservation")
        retained = self.library.prepare("delete", item, revision)
        deleted = self.library.execute(retained, "delete", item, revision)
        _, deleted_revision = deleted.references[0]
        pending = self.library.prepare("restore", item, deleted_revision)
        other = str(uuid4())
        protected = (
            ("create", f"record:{item}:{revision}", "creator"),
            ("delete", retained.nonce, "deleter"),
            ("restore", pending.nonce, "restorer"),
            ("create", item, "creator"),
            ("create", self.record.summary.identity, "creator"),
            ("create", self.schedule_request["id"], "creator"),
            ("unfamiliar", other, "creator"),
        )
        self.audit.record(collection, (*protected, ("create", old.nonce, "creator")))
        self.assertEqual(
            json.loads(present(json.dumps({"id": item}), self.audit, scope=collection))["author"],
            "VestaHome Assistant",
        )
        plan = retention.plan_retention(self.data)
        self.assertEqual(plan.expired_operations, 1)
        self.assertIn((collection, "create", old.nonce), plan.keys)
        backup.backup(self.data, self.destination)
        self.assertEqual(
            retention.apply_retention(self.data, self.destination, plan, confirm=True),
            plan.removable,
        )
        self.assertIsNone(self.audit.resolve(collection, "create", old.nonce))
        for action, subject, actor in protected:
            self.assertEqual(self.audit.resolve(collection, action, subject), actor)
        self.assertEqual(
            json.loads(present(json.dumps({"id": item}), self.audit, scope=collection))["author"],
            "VestaHome Assistant",
        )
        self.assertEqual(self.library.reconcile(retained), deleted)
        self.assertIsNone(self.library.reconcile(pending))
        with self.assertRaisesRegex(LibraryError, "operation_expired"):
            self.library.reconcile(old)
        restored = self.library.execute(pending, "restore", item, deleted_revision)
        self.assertEqual(self.library.reconcile(pending), restored)
        self.assertEqual(restored.references[0][0], item)
        self.assertEqual(retention.plan_retention(self.data).expired_operations, 0)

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
