"""Real abrupt exits and verified native backups in owned temporary catalog stores."""

import json
import os
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from dataclasses import asdict, fields
from types import SimpleNamespace
from unittest.mock import patch

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE, ROOT

from custom_components.vestahome import library_database
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import APPLICATION_ID, LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository


class CatalogCrashBackupTests(CatalogMutationFixture, unittest.TestCase):
    def test_first_installation_crash_preserves_partial_file_or_complete_catalog(self):
        for phase in ("installation-before", "installation-after"):
            path = self.root / phase / "catalog1.sqlite3"
            self.run_child(path, phase)
            self.assertTrue(path.is_file())
            owner = InstallationRepository(path)
            if phase == "installation-before":
                before = path.read_bytes()
                with self.assertRaises(LibraryStorageError):
                    owner.validate_startup()
                self.assertEqual(path.read_bytes(), before)
                self.assertFalse(owner.catalog_supported)
            else:
                owner.validate_startup()
                self.assertTrue(owner.catalog_supported)
                self.assertEqual(len(owner.page_items().entries), 30)
                owner.validate_startup()
                self.assertEqual(len(owner.page_items().entries), 30)

    def store(self, path):
        store = CatalogRepository(path, self.text, new_id=self.new_id, now=self.now)
        store.validate_startup()
        return store

    def execute(self, store, command, *args, **kwargs):
        return store.execute(store.prepare(command, *args, **kwargs), command, *args, **kwargs)

    def test_atomic_saved_edit_exit_preserves_name_category_link_or_complete_receipt(self):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID

        for phase in ("overlay", "archive", "before", "after"):
            with self.subTest(phase=phase):
                path = self.fresh()
                store = self.store(path)
                result = self.execute(
                    store, "replace_original", store.review_original(CANDLE), board("Red")
                )
                identity, revision = result.references[0]
                original = store.get(identity)
                args = (identity, revision, "Personal candle", SAVED_CATEGORY_ID)
                token = store.prepare("edit", *args)
                self.run_child(path, phase, token=asdict(token), command="edit", args=args)
                reopened = self.store(path)
                committed = reopened.reconcile(token)
                self.assertEqual(committed is not None, phase == "after")
                item = reopened.get(identity)
                self.assertEqual(
                    item.name, "Personal candle" if phase == "after" else original.name
                )
                self.assertEqual(
                    item.category_id,
                    SAVED_CATEGORY_ID if phase == "after" else original.category_id,
                )
                self.assertEqual(reopened.get_original(CANDLE)[1].hidden, phase != "after")
                final = reopened.execute(token, "edit", *args)
                self.assertEqual(final.references, ((identity, revision + 1),))
                self.assertEqual(final.generation, result.generation + 1)
                self.assertEqual(reopened.get(identity).message, original.message)

    def test_saved_batch_exit_keeps_all_active_or_all_deleted_with_one_receipt(self):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID

        for phase in ("archive", "overlay", "before", "after"):
            with self.subTest(phase=phase):
                path = self.fresh()
                store = self.store(path)
                first = self.execute(
                    store, "create", "Personal", SAVED_CATEGORY_ID, board("Blue")
                ).references[0][0]
                linked = self.execute(
                    store, "replace_original", store.review_original(CANDLE), board("Red")
                )
                second = linked.references[0][0]
                original = store.get_original(CANDLE)[1]
                args = ([first, second], linked.generation)
                token = store.prepare("delete_selected", *args)
                self.run_child(
                    path, phase, token=asdict(token), command="delete_selected", args=args
                )
                reopened = self.store(path)
                committed = reopened.reconcile(token)
                self.assertEqual(committed is not None, phase == "after")
                self.assertEqual(
                    [reopened.get(identity).trashed for identity in (first, second)],
                    [phase == "after"] * 2,
                )
                result = reopened.execute(token, "delete_selected", *args)
                self.assertEqual(result.affected, 2)
                self.assertEqual(result.generation, linked.generation + 1)
                state = reopened.get_original(CANDLE)[1]
                self.assertEqual(state.revision, original.revision + 1)
                self.assertTrue(state.hidden)
                self.assertEqual(state.replacement_id, second)

    def run_child(self, path, phase, **request):
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=self.directory.name, TMP=self.directory.name)
        child = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-W",
                "error",
                str(ROOT / "tools/catalog_crash_child.py"),
                phase,
                self.directory.name,
                path.name,
            ],
            input=json.dumps(request).encode("utf-8"),
            capture_output=True,
            timeout=20,
            env=environment,
            cwd=ROOT,
        )
        self.assertEqual(child.returncode, 73, child.stderr.decode("utf-8"))
        self.assertEqual((child.stdout, child.stderr), (b"", b""))

    def red(self):
        return LogicalMessage([["Red"] * 22 for _ in range(6)])

    def review_data(self, review):
        result = {field.name: getattr(review, field.name) for field in fields(review)}
        result["message"] = review.message.to_json()
        return result

    def test_abrupt_exit_before_and_after_commit_preserves_retry_identity(self):
        for phase in ("before", "after"):
            with self.subTest(phase=phase):
                path = self.fresh()
                store = self.store(path)
                review = store.review_original(CANDLE)
                token = store.prepare("replace_original", review, self.red())
                self.run_child(
                    path,
                    phase,
                    token=asdict(token),
                    command="replace_original",
                    review=self.review_data(review),
                )
                if phase == "before":
                    journal = path.with_name(path.name + "-journal")
                    self.assertGreater(journal.stat().st_size, 512)
                    self.assertNotEqual(journal.read_bytes()[:8], bytes(8))
                reopened = self.store(path)
                outcome = reopened.reconcile(token)
                self.assertEqual(outcome is None, phase == "before")
                result = reopened.execute(token, "replace_original", review, self.red())
                self.assertEqual(result.generation, 1)
                self.assertEqual(len(self.users(path)), 1)
                self.assertEqual(reopened.get(result.references[0][0]).message, self.red())

    def test_bulk_recovery_abrupt_exit_keeps_entire_batch_or_committed_receipt(self):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID

        for phase in ("archive", "before", "after"):
            with self.subTest(phase=phase):
                path = self.fresh()
                store = self.store(path)
                created = self.execute(store, "create", "Deleted", SAVED_CATEGORY_ID, board("Blue"))
                identity, revision = created.references[0]
                self.execute(store, "delete", identity, revision)
                replacement = self.execute(
                    store, "replace_original", store.review_original(CANDLE), board("Red")
                )
                arguments = ([identity, CANDLE], replacement.generation)
                token = store.prepare("restore_selected", *arguments)
                self.run_child(
                    path,
                    phase,
                    token=asdict(token),
                    command="restore_selected",
                    args=list(arguments),
                )
                reopened = self.store(path)
                result = reopened.reconcile(token)
                self.assertEqual(result is None, phase != "after")
                self.assertEqual(reopened.get(identity).trashed, phase != "after")
                self.assertEqual(reopened.get_original(CANDLE)[1].hidden, phase != "after")
                revised = reopened.get(replacement.references[0][0])
                self.assertFalse(revised.trashed)
                self.assertEqual(revised.name, "Candle - revised" if phase == "after" else "Candle")
                result = reopened.execute(token, "restore_selected", *arguments)
                self.assertEqual(
                    (result.affected, result.generation), (2, replacement.generation + 1)
                )
                self.assertFalse(reopened.get(identity).trashed)
                self.assertFalse(reopened.get_original(CANDLE)[1].hidden)

    def test_bulk_purge_abrupt_exit_keeps_entire_batch_or_original_count_receipt(self):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID

        for phase in ("overlay", "before", "after"):
            with self.subTest(phase=phase):
                path = self.fresh()
                store = self.store(path)
                created = self.execute(store, "create", "Deleted", SAVED_CATEGORY_ID, board("Blue"))
                identity, revision = created.references[0]
                deleted = self.execute(store, "delete", identity, revision)
                hidden = self.execute(store, "hide_original", CANDLE, 1, deleted.generation)
                arguments = ([CANDLE, identity], hidden.generation)
                token = store.prepare("purge_selected", *arguments)
                self.run_child(
                    path, phase, token=asdict(token), command="purge_selected", args=list(arguments)
                )
                reopened = self.store(path)
                result = reopened.reconcile(token)
                self.assertEqual(result is None, phase != "after")
                self.assertEqual(reopened.get_original(CANDLE)[1].purged, phase == "after")
                entries = reopened.page_items(trashed=True).entries
                self.assertEqual(
                    {entry.id for entry in entries},
                    set() if phase == "after" else {CANDLE, identity},
                )
                result = reopened.execute(token, "purge_selected", *arguments)
                self.assertEqual(
                    (result.affected, result.references, result.generation),
                    (2, (), hidden.generation + 1),
                )
                self.assertEqual(reopened.page_items(trashed=True).entries, ())

    def test_exit_after_archive_or_detach_rolls_back_both_user_and_overlay(self):
        for phase in ("archive", "overlay"):
            with self.subTest(phase=phase):
                path = self.fresh()
                store = self.store(path)
                first = self.execute(
                    store, "replace_original", store.review_original(CANDLE), board("Blue")
                )
                item = store.get(first.references[0][0])
                if phase == "archive":
                    review = store.review_original(CANDLE)
                    args = ("replace_original", review, self.red())
                    request = {"command": "replace_original", "review": self.review_data(review)}
                else:
                    args = ("rename", item.id, item.revision, "Detached")
                    request = {"command": "rename", "args": list(args[1:])}
                token = store.prepare(*args)
                self.run_child(path, phase, token=asdict(token), **request)
                reopened = self.store(path)
                self.assertEqual(reopened.get(item.id), item)
                self.assertEqual(reopened.get_original(CANDLE)[1].replacement_id, item.id)
                self.assertEqual(len(self.users(path)), 1)
                self.assertIsNone(reopened.reconcile(token))
                reopened.execute(token, *args)
                self.inspect(path)

    def test_exit_during_category_delete_restores_all_members_before_retry(self):
        path = self.fresh()
        store = self.store(path)
        self.execute(store, "replace_original", store.review_original(CANDLE), board("Blue"))
        birthday = store.get_original(CANDLE)[0].category_id
        self.execute(store, "create", "User", birthday, board("White"))
        generation = store.page_items().generation
        args = ("delete_category", birthday, 1, generation)
        token = store.prepare(*args, disposition="delete")
        self.run_child(
            path,
            "category",
            token=asdict(token),
            command=args[0],
            args=list(args[1:]),
            kwargs={"disposition": "delete"},
        )
        reopened = self.store(path)
        self.assertEqual(reopened.page_categories(include_counts=True).counts.active, 31)
        self.assertEqual(reopened.page_items().generation, generation)
        self.assertIsNone(reopened.reconcile(token))
        self.assertEqual(reopened.execute(token, *args, disposition="delete").affected, 2)
        self.inspect(path)

    def test_recovery_is_only_for_rollback_error_and_guards_header_before_write(self):
        path = self.fresh()
        store = self.store(path)
        error = sqlite3.OperationalError("synthetic")
        error.sqlite_errorcode = sqlite3.SQLITE_READONLY
        with patch.object(store.database, "_connect", side_effect=error) as connect:
            with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                store.validate_startup()
            self.assertEqual(connect.call_count, 1)
        error.sqlite_errorcode = sqlite3.SQLITE_READONLY_ROLLBACK
        for pragma, value, code in (
            ("application_id", 0, "invalid_library_store"),
            ("user_version", 4, "unsupported_library_schema"),
        ):
            with self.subTest(pragma=pragma):
                self.corrupt(path, f"PRAGMA application_id={APPLICATION_ID}")
                self.corrupt(path, "PRAGMA user_version=5")
                self.corrupt(path, f"PRAGMA {pragma}={value}")
                before = path.read_bytes()
                with patch.object(store.database, "_connect", side_effect=error) as connect:
                    with self.assertRaisesRegex(LibraryStorageError, code):
                        store.validate_startup()
                    self.assertEqual(connect.call_count, 1)
                self.assertEqual(path.read_bytes(), before)

    def test_native_recovery_disallows_validator_dml(self):
        path = self.fresh()
        store = self.store(path)
        review = store.review_original(CANDLE)
        token = store.prepare("replace_original", review, self.red())
        self.run_child(
            path,
            "before",
            token=asdict(token),
            command="replace_original",
            review=self.review_data(review),
        )

        def invalid(records, **_kwargs):
            records.connection.execute("UPDATE collection SET generation=99")

        with patch(
            "custom_components.vestahome.library_catalog_repository.validate", side_effect=invalid
        ):
            with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                store.validate_startup()
        reopened = self.store(path)
        self.assertEqual(reopened.page_items().generation, 0)
        self.assertIsNone(reopened.reconcile(token))

    def test_backup_reopens_catalog_payloads_links_and_receipts_without_overwrite(self):
        path = self.fresh()
        store = self.store(path)
        review = store.review_original(CANDLE)
        args = ("replace_original", review, board("Blue"))
        token = store.prepare(*args)
        outcome = store.execute(token, *args)
        destination = self.root / "verified.sqlite3"
        before = path.read_bytes()
        self.assertEqual(store.backup(destination).generation, outcome.generation)
        self.assertEqual(path.read_bytes(), before)
        copied = self.store(destination)
        self.assertEqual(copied.reconcile(token), outcome)
        self.assertEqual(copied.get(outcome.references[0][0]).message, board("Blue"))
        self.assertEqual(copied.get_original(CANDLE), store.get_original(CANDLE))
        for target in (destination, path):
            with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
                store.backup(target)
        self.assertEqual(path.read_bytes(), before)

    def test_backup_deadline_and_abrupt_exit_preserve_source_and_failed_destination(self):
        path = self.fresh()
        store = self.store(path)
        before = path.read_bytes()
        clock = iter((0.0, 1.0))
        destination = self.root / "incomplete.sqlite3"
        with patch.object(library_database, "time", SimpleNamespace(monotonic=lambda: next(clock))):
            with self.assertRaisesRegex(LibraryStorageError, "backup_incomplete"):
                store.backup(destination, timeout=0.01)
        self.assertTrue(destination.exists())
        self.assertEqual(path.read_bytes(), before)
        self.run_child(path, "backup")
        target = self.root / "backup.sqlite3"
        self.assertTrue(target.exists())
        self.assertEqual(path.read_bytes(), before)
        with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
            store.backup(target)
        self.store(path)

    def test_backup_includes_committed_wal_pages_and_rejects_corrupt_source(self):
        path = self.fresh()
        store = self.store(path)
        with closing(sqlite3.connect(path, autocommit=True)) as writer:
            self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
            writer.execute("PRAGMA wal_autocheckpoint=0")
            # Keep a reader in WAL so the per-operation writer's close cannot
            # checkpoint/delete the very journal this fixture must exercise.
            writer.execute("BEGIN")
            writer.execute("SELECT generation FROM collection").fetchone()
            result = self.execute(
                store, "replace_original", store.review_original(CANDLE), board("Blue")
            )
            self.assertGreater(path.with_name(path.name + "-wal").stat().st_size, 32)
            destination = self.root / "wal-copy.sqlite3"
            store.backup(destination)
            copied = self.store(destination)
            self.assertEqual(copied.get(result.references[0][0]).message, board("Blue"))
            self.assertEqual(copied.get_original(CANDLE), store.get_original(CANDLE))
            writer.execute("COMMIT")
            writer.execute("UPDATE catalog_state SET manifest_sha256=zeroblob(32)")
            target = self.root / "not-created.sqlite3"
            journal = path.with_name(path.name + "-wal")
            before = path.read_bytes(), journal.read_bytes()
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                store.backup(target)
            self.assertFalse(target.exists())
            self.assertEqual((path.read_bytes(), journal.read_bytes()), before)
