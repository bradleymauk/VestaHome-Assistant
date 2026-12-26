"""Attribution bundles and explicit retired-scope retention in synthetic stores."""

import io
import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing, nullcontext, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import attribution_retention as retention
from custom_components.vestahome import content_backup as backup
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.author_presentation import present
from custom_components.vestahome.content_admin import main
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_publication import publish_playground
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_receipts import RECEIPT_WINDOW
from custom_components.vestahome.native_attribution import SCOPE, receipt
from custom_components.vestahome.native_playground_authority import access
from custom_components.vestahome.native_removals import NativeRemovals
from custom_components.vestahome.schedule_store import ScheduleStore
from tests import owned_merge_backup_fixture as merge
from tests.test_history_repository import capture
from tests.test_scheduling import NOW, definition, request


class AttributionBackupCases:
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="vestahome-content-backup-")))
        self.data = self.root / "source"
        self.destination, self.restored = self.root / "backup", self.root / "restored"
        selector = InstallationRepository(self.data / "library.sqlite3")
        self.collection = selector.validate_startup().collection_id
        self.library = selector.repository
        self.actor = access(self.library)
        self.history = HistoryInstallation(self.data / "publication.sqlite3")
        self.schedules = ScheduleStore(self.data / "publication.sqlite3", history=self.history)

    def product_scope(self):
        return self.library.note_scope() if self.product == "Note" else nullcontext()

    def prepare(self, command, **arguments):
        generation = int(self.library.query(self.actor, {"op": "policy"})["generation"])
        with self.product_scope():
            token, warning = self.library.prepare(
                self.actor.authority,
                self.actor.actor,
                command,
                arguments,
                generation,
                self.collection,
                before_commit=self.actor.check,
            )
        return token, command, arguments, generation, warning

    def execute(self, prepared):
        token, command, arguments, generation, warning = prepared
        with self.product_scope():
            return self.library.execute(
                self.actor.authority,
                self.actor.actor,
                token,
                command,
                arguments,
                generation,
                self.collection,
                before_commit=self.actor.check,
                confirmed=warning,
            )

    def reconcile(self, token):
        with self.product_scope():
            return self.library.reconcile(self.actor, token)

    def board(self, identity):
        with self.product_scope():
            return self.library.query(self.actor, {"op": "get", "identity": identity})

    def populate(self):
        self.history.initialize()
        self.record = capture(1, source="playground")
        publish_playground(
            self.history.repository, self.library, self.record, 0, 0, access=self.actor
        )
        frame = NoteMessage.blank() if self.product == "Note" else self.record.message
        prepared = self.prepare(
            "create", name="Synthetic saved item", category_id=SAVED_CATEGORY_ID, message=frame
        )
        self.token = prepared[0]
        self.result = self.execute(prepared)
        state = self.schedules.initialize()
        self.schedule_request = request(
            state, id=str(uuid4()), definition=definition(repeat="daily")
        )
        self.schedules.mutate(self.schedule_request, NOW, "UTC")

    def archive(self):
        return backup.backup(self.data, self.destination)

    def actors(self):
        self.populate()
        self.audit = AttributionStore(self.data / backup.ATTRIBUTION_DATABASE)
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
        NativeRemovals(self.audit).prepare("removed-board", receipt("creator", "delete_board"))

    def test_roundtrip_preserves_sql_actor_scopes_and_native_actions(self):
        self.actors()
        expected = self.archive()
        manifest = json.loads((self.destination / backup.COMPLETE).read_bytes())
        self.assertEqual(manifest["version"], backup.BACKUP_VERSION)
        self.assertIn(backup.ATTRIBUTION_DATABASE, manifest["stores"])
        archived = AttributionStore(self.destination / backup.ATTRIBUTION_DATABASE)
        self.assertEqual(archived.snapshot(), expected.attribution)
        self.assertNotIn("native-removals.json", manifest["files"])
        self.assertEqual(archived.native_removal_rows(), expected.removals)
        self.assertEqual(archived.native_removal_rows(), self.audit.native_removal_rows())
        scope = self.schedules.snapshot()["store_id"]
        self.assertEqual(
            archived.resolve(scope, "schedule_creator", "future"),
            "creator",
        )
        view = json.loads(
            present(json.dumps({"entries": [{"id": "future"}]}), archived, scope=scope)
        )
        self.assertEqual(view["entries"], [{"id": "future", "author": "VestaHome Assistant"}])

    def test_retired_profile_sidecar_is_refused_and_preserved(self):
        old = self.data / "user-profiles.json"
        raw = b'{"version":1,"names":{"creator":"Retired"},"actions":{}}'
        old.write_bytes(raw)
        with self.assertRaisesRegex(backup.BackupError, "content_store_missing"):
            self.archive()
        self.assertFalse(self.destination.exists())
        self.assertFalse((self.data / backup.ATTRIBUTION_DATABASE).exists())
        self.assertEqual(old.read_bytes(), raw)

    def test_retired_native_removal_file_is_refused_and_preserved(self):
        old = self.data / "native-removals.json"
        raw = b'{"version":1,"entries":{}}'
        old.write_bytes(raw)
        with self.assertRaisesRegex(backup.BackupError, "content_store_missing"):
            self.archive()
        self.assertFalse(self.destination.exists())
        self.assertFalse((self.data / backup.ATTRIBUTION_DATABASE).exists())
        self.assertEqual(old.read_bytes(), raw)

    def test_corrupt_future_and_unregistered_metadata_refuse_bundle_without_reset(self):
        self.actors()
        marker = self.audit.marker.read_bytes()
        self.audit.marker.unlink()
        with self.assertRaises(backup.BackupError):
            self.archive()
        self.assertFalse(self.destination.exists())
        self.audit.marker.write_bytes(marker)
        with closing(sqlite3.connect(self.audit.path)) as connection:
            connection.execute("PRAGMA user_version=99")
        original = self.audit.path.read_bytes()
        with self.assertRaises(backup.BackupError):
            self.archive()
        self.assertEqual(self.audit.path.read_bytes(), original)

    def test_retention_refuses_an_archive_with_an_older_publication_original(self):
        self.actors()
        originals = self.history
        actor = "a" * 64
        original = dict(
            collection=self.collection,
            operation=str(uuid4()),
            permit=str(uuid4()),
            target=str(uuid4()),
            name="Synthetic target",
            zone="UTC",
            quiet_blocked=False,
            fingerprint="b" * 64,
            state="uncertain",
        )
        originals.retain_publication_original(actor, original, first=True)
        sealed = self.archive()
        published = dict(original, state="published")
        originals.retain_publication_original(actor, published, first=False)
        before = self.audit.snapshot()
        plan = retention.plan_retention(self.data)
        with self.assertRaisesRegex(backup.BackupError, "attribution_retention_changed"):
            retention.apply_retention(self.data, self.destination, plan, confirm=True)
        self.assertEqual(self.audit.snapshot(), before)
        self.assertEqual(
            originals.read_publication_original(original["operation"])["receipt"], published
        )
        self.assertEqual(backup.validate_backup(self.destination), sealed)
        self.assertEqual(
            HistoryInstallation(self.destination / "publication.sqlite3").read_publication_original(
                original["operation"]
            )["receipt"],
            original,
        )

        fresh_archive = self.root / "current-archive"
        backup.backup(self.data, fresh_archive)
        next_original = dict(original, operation=str(uuid4()))

        def try_write_original():
            with self.assertRaisesRegex(LibraryError, "publication_original_unavailable"):
                originals.retain_publication_original(actor, next_original, first=True)

        with patch.object(retention, "_before_commit", side_effect=try_write_original):
            self.assertEqual(
                retention.apply_retention(self.data, fresh_archive, plan, confirm=True), 2
            )
        self.assertIsNone(originals.read_publication_original(next_original["operation"]))
        self.assertEqual(
            originals.read_publication_original(original["operation"])["receipt"], published
        )

    def test_retention_refuses_an_archive_missing_a_new_library_original(self):
        self.actors()
        self.archive()
        original = self.prepare("add_category", name="Reserved category")[0]
        self.assertIsNone(self.reconcile(original))
        before = self.audit.snapshot()
        plan = retention.plan_retention(self.data)
        with self.assertRaisesRegex(backup.BackupError, "attribution_retention_changed"):
            retention.apply_retention(self.data, self.destination, plan, confirm=True)
        self.assertEqual(self.audit.snapshot(), before)
        self.assertIsNone(self.reconcile(original))

    def test_retention_refuses_an_archive_missing_a_merge_resolution(self):
        self.actors()
        merge.enroll(self.library)
        self.archive()
        metadata = self.library.validate_startup()
        value = merge.proposal(self.collection)
        resolution = merge.exchange(self.library, merge.original_request(value, "merge_resolve"))
        self.assertEqual(resolution["reason"], "merge_operation_closed")
        self.assertEqual(self.library.validate_startup(), metadata)
        before = self.audit.snapshot()
        plan = retention.plan_retention(self.data)
        with self.assertRaisesRegex(backup.BackupError, "attribution_retention_changed"):
            retention.apply_retention(self.data, self.destination, plan, confirm=True)
        self.assertEqual(self.audit.snapshot(), before)
        self.assertEqual(resolution, merge.exchange(self.library, merge.original_request(value)))

    def test_retired_profile_appearing_during_backup_invalidates_incomplete_bundle(self):
        self.actors()
        old = self.data / "user-profiles.json"

        def changed(_directory, phase):
            if phase == "library.sqlite3":
                old.write_bytes(b'{"version":1,"names":{},"actions":{}}')

        with patch.object(backup, "_phase", side_effect=changed):
            with self.assertRaises(backup.BackupError):
                self.archive()
        self.assertFalse((self.destination / backup.COMPLETE).exists())
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(self.destination)
        self.assertTrue(old.is_file())

    def test_actor_writes_cannot_commit_between_content_and_metadata_copies(self):
        self.actors()
        attempts = []

        def blocked(_directory, phase):
            if phase == "library.sqlite3":
                attempts.append(phase)
                with self.assertRaises(LibraryStorageError):
                    self.audit.record("concurrent-scope", (("create", "subject", "creator"),))

        with patch.object(backup, "_phase", side_effect=blocked):
            result = self.archive()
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
        self.archive()
        self.assertEqual(
            retention.apply_retention(self.data, self.destination, plan, confirm=True), 2
        )
        remaining = self.audit.snapshot()
        self.assertIn(
            ("retired-store", "schedule_creator", "retired-schedule", "creator"), remaining
        )
        self.assertTrue(any(row[0] == SCOPE for row in remaining))
        self.assertEqual(
            backup.validate_backup(self.destination).attribution,
            before,
        )
        self.assertEqual(retention.plan_retention(self.data).removable, 0)

    def test_changed_plan_or_backup_and_commit_failure_never_prune_evidence(self):
        self.actors()
        self.archive()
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
        destination = self.execute(
            self.prepare("add_category", name="Move destination")
        ).references[0][0]

        def move(category):
            revision = int(self.board(identity)["revision"])
            prepared = self.prepare(
                "move", identity=identity, revision=revision, category_id=category
            )
            token = prepared[0]
            result = self.execute(prepared)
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

        original_category = self.board(identity)["category_id"]
        expired, _ = move(destination)
        retained, result = move(original_category)
        current, latest = move(destination)
        reserved = None
        # Expire just the first move. Later receipts continue to protect an
        # older revision and the current revision, plus an unresolved nonce.
        for _ in range(RECEIPT_WINDOW - 2):
            reserved = self.prepare(
                "move",
                identity=identity,
                revision=latest.references[0][1],
                category_id=original_category,
            )[0]
        self.audit.record(collection, (("move", reserved.nonce, "creator"),))
        self.audit.record(collection, (("move", "record:unrecognized:2", "creator"),))
        before = self.audit.snapshot()
        self.archive()
        plan = retention.plan_retention(self.data)
        self.assertEqual(plan.removable, 4)
        self.assertEqual(
            retention.apply_retention(self.data, self.destination, plan, confirm=True), 4
        )
        self.assertIsNone(self.audit.resolve(collection, "move", expired.nonce))
        self.assertIsNone(self.audit.resolve(collection, "move", f"record:{identity}:2"))
        for token, outcome in ((retained, result), (current, latest)):
            self.assertEqual(self.reconcile(token), outcome)
            self.assertEqual(self.audit.resolve(collection, "move", token.nonce), "creator")
            revision = outcome.references[0][1]
            self.assertEqual(
                self.audit.resolve(collection, "move", f"record:{identity}:{revision}"), "creator"
            )
        self.assertIsNone(self.reconcile(reserved))
        self.assertEqual(self.audit.resolve(collection, "move", reserved.nonce), "creator")
        self.assertEqual(self.audit.resolve(collection, "move", "record:unrecognized:2"), "creator")
        self.assertEqual(
            backup.validate_backup(self.destination).attribution,
            before,
        )
        self.assertEqual(retention.plan_retention(self.data).removable, 0)

    def test_organization_retention_keeps_restore_author_receipts_and_unknown_revisions(self):
        self.actors()
        collection = self.token.collection_id

        def execute(command, **arguments):
            prepared = self.prepare(command, **arguments)
            return prepared[0], self.execute(prepared)

        category_token, folder = execute("add_category", name="Audit destination")
        category, category_revision = folder.references[0]
        identity, revision = self.result.references[0]
        move_token, moved = execute(
            "move", identity=identity, revision=revision, category_id=category
        )
        move_revision = moved.references[0][1]
        _, deleted = execute("delete", identity=identity, revision=move_revision)
        purged_token, _ = execute("purge", identity=identity, revision=deleted.references[0][1])

        for _ in range(RECEIPT_WINDOW):
            self.prepare("add_category", name="Synthetic reservation")
        retained_token, retained_folder = execute("add_category", name="Retained category")
        retained_id, retained_revision = retained_folder.references[0]
        arguments = dict(
            name="Recoverable Board",
            category_id=category,
            message=NoteMessage.blank() if self.product == "Note" else LogicalMessage.blank(),
        )
        _, restore_source = execute("create", **arguments)
        recoverable, original_revision = restore_source.references[0]
        _, trashed = execute("delete", identity=recoverable, revision=original_revision)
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
        self.archive()
        self.assertEqual(
            retention.apply_retention(self.data, self.destination, plan, confirm=True),
            plan.removable,
        )
        for action, subject in protected:
            self.assertEqual(self.audit.resolve(collection, action, subject), "creator")
        self.assertEqual(self.reconcile(retained_token), retained_folder)
        _, restored = execute("restore", identity=recoverable, revision=trashed.references[0][1])
        self.assertEqual(restored.references[0][0], recoverable)
        self.assertEqual(
            backup.validate_backup(self.destination).attribution,
            before,
        )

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
        self.archive()
        self.assertEqual(
            retention.apply_retention(self.data, self.destination, plan, confirm=True),
            plan.removable,
        )
        for action, subject, actor in protected:
            self.assertEqual(self.audit.resolve(state.store_id, action, subject), actor)
        self.assertEqual(history.list_metadata(), (state, rows))
        self.assertEqual(history.delete(state.store_id, before_delete, operation, target), receipt)
        self.assertEqual(
            backup.validate_backup(self.destination).attribution,
            before,
        )
        self.assertEqual(retention.plan_retention(self.data).removable, 0)

    def test_expired_operation_cleanup_preserves_visible_author_and_original_outcomes(self):
        self.actors()
        collection = self.token.collection_id
        item, revision = self.result.references[0]
        old = self.token
        for _ in range(RECEIPT_WINDOW):
            self.prepare("add_category", name="Synthetic reservation")
        prepared = self.prepare("delete", identity=item, revision=revision)
        retained = prepared[0]
        deleted = self.execute(prepared)
        _, deleted_revision = deleted.references[0]
        restore = self.prepare("restore", identity=item, revision=deleted_revision)
        pending = restore[0]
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
        self.archive()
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
        self.assertEqual(self.reconcile(retained), deleted)
        self.assertIsNone(self.reconcile(pending))
        with self.assertRaisesRegex(LibraryError, "operation_expired"):
            self.reconcile(old)
        restored = self.execute(restore)
        self.assertEqual(self.reconcile(pending), restored)
        self.assertEqual(restored.references[0][0], item)
        self.assertEqual(retention.plan_retention(self.data).expired_operations, 0)

    def test_offline_cli_requires_stopped_host_fresh_token_and_explicit_confirmation(self):
        self.actors()
        self.archive()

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

    def test_abrupt_exit_after_actor_copy_never_accepts_partial_bundle(self):
        self.actors()
        expected = self.archive()
        root = Path(__file__).parents[1]
        target = self.root / "crash-actors"
        child = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-W",
                "error",
                str(root / "tools/content_backup_child.py"),
                str(self.data),
                str(target),
                backup.ATTRIBUTION_DATABASE,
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


class FlagshipAttributionBackupTests(AttributionBackupCases, unittest.TestCase):
    product = "Flagship"


class NoteAttributionBackupTests(AttributionBackupCases, unittest.TestCase):
    product = "Note"
