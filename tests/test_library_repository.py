"""Durable user-only Library mutations in disposable databases, never real HA."""

import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError, MemoryLibrary
from custom_components.vestahome.domain.library_names import LibraryNameError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_records import LibraryRecords
from custom_components.vestahome.library_repository import SqliteLibrary

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 1, 1, tzinfo=UTC)


class LibraryRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "library.sqlite3"
        LibraryDatabase(self.path).create()
        self.ids = iter(UUID(int=index) for index in range(1, 1000))
        self.store = SqliteLibrary(self.path, new_id=lambda: next(self.ids), now=lambda: NOW)
        self.blank = LogicalMessage.blank()
        bits = [list(row) for row in self.blank.bits]
        bits[0][0] = "Red"
        self.red = LogicalMessage(bits)

    def rows(self, statement, parameters=()):
        # Test-only bounded synthetic inspection; not an admitted list API.
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            return connection.execute(statement, parameters).fetchall()

    def snapshot(self):
        return tuple(
            self.rows("SELECT * FROM " + table + " ORDER BY 1")
            for table in ("collection", "categories", "items", "markers")
        )

    def test_create_reopen_cross_category_duplicate_and_payload_preservation(self):
        category = self.store.add_category(" Birthday ")
        item = self.store.create(" Candle ", category.id, self.red)
        reopened = SqliteLibrary(self.path)
        self.assertEqual(reopened.get(item.id), item)
        self.assertEqual(reopened.get_category(category.id), category)
        self.assertEqual(item.name, "Candle")
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            reopened.create("CANDLE", SAVED_CATEGORY_ID, self.blank)
        self.assertEqual(self.snapshot(), before)
        LibraryDatabase(self.path).inspect()

    def test_explicit_product_library_stores_note_samples_and_recovers_the_original(self):
        path = self.path.with_name("product-library.sqlite3")
        LibraryDatabase(path).create(products=True)
        store = SqliteLibrary(path, products=True)
        sample_path = ROOT / "tests/fixtures/note-library-samples-v1.json"
        samples = json.loads(sample_path.read_text(encoding="utf-8"))["boards"]
        arguments = [
            (sample["name"], SAVED_CATEGORY_ID, NoteMessage.from_data(sample["frame"]))
            for sample in samples
        ]
        generation = self.store.generation
        with self.assertRaisesRegex(LibraryError, "invalid_operation"):
            self.store.prepare("create", *arguments[0])
        self.assertEqual(self.store.generation, generation)
        for name, category, frame in arguments:
            token = store.prepare("create", name, category, frame)
            committed = store.execute(token, "create", name, category, frame)
            self.assertEqual(store.reconcile(token), committed)
            self.assertEqual(store.execute(token, "create", name, category, frame), committed)
        flagship = store.create(samples[0]["name"], SAVED_CATEGORY_ID, self.blank)

        reopened = SqliteLibrary(path, products=True)
        reopened.validate_startup()
        self.assertEqual(len(reopened.page_items().entries), 1)
        self.assertEqual(len(reopened.page_items(product="Note").entries), 3)
        self.assertEqual(reopened.page_categories(include_counts=True).counts.active, 1)
        self.assertEqual(
            reopened.page_categories(include_counts=True, product="Note").counts.active, 3
        )
        cursor = reopened.page_items(product="Note", limit=1).next_cursor
        with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
            reopened.page_items(cursor=cursor)
        with self.assertRaisesRegex(LibraryError, "invalid_product"):
            reopened.page_items(product="NoteArray")
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            SqliteLibrary(path).validate_startup()

        note = reopened.find_name(samples[0]["name"], product="Note")
        self.assertEqual(note.message, arguments[0][2])
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            reopened.create(*arguments[0])
        with self.assertRaisesRegex(LibraryError, "invalid_message"):
            reopened.overwrite(note.id, note.revision, self.blank)
        trashed = reopened.delete(note.id, note.revision)
        self.assertEqual(reopened.page_items(product="Note", trashed=True).entries[0].id, note.id)
        self.assertEqual(
            reopened.page_categories(include_counts=True, product="Note").counts.deleted, 1
        )
        recovered = reopened.restore(trashed.id, trashed.revision)
        self.assertEqual(
            (recovered.id, recovered.name, recovered.message), (note.id, note.name, note.message)
        )
        self.assertEqual(reopened.find_name(note.name).id, flagship.id)

    def test_overwrite_preserves_target_and_archives_full_prior_record_atomically(self):
        item = self.store.create("Candle", SAVED_CATEGORY_ID, self.red)
        replacement, backup = self.store.overwrite(item.id, item.revision, self.blank)
        self.assertEqual(
            (replacement.id, replacement.category_id, replacement.order, replacement.name),
            (item.id, item.category_id, item.order, item.name),
        )
        self.assertEqual(backup.message, self.red)
        self.assertEqual(backup.captured_utc, item.captured_utc)
        self.assertTrue(backup.trashed)
        self.assertNotEqual(backup.id, replacement.id)
        self.assertEqual(self.store.get(backup.id), backup)
        self.assertEqual(self.store.get(item.id), replacement)
        self.assertEqual(self.store.generation, 2)
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.store.overwrite(item.id, item.revision, self.red)
        self.assertEqual(self.snapshot(), before)

    def test_failure_between_archive_and_replacement_rolls_back_all_rows_and_generation(self):
        item = self.store.create("Candle", SAVED_CATEGORY_ID, self.red)
        before = self.snapshot()
        original = LibraryRecords.write_item

        def injected(records, value):
            original(records, value)
            if value.id == item.id:
                raise sqlite3.OperationalError("synthetic private SQL payload")

        with patch.object(LibraryRecords, "write_item", injected):
            with self.assertRaisesRegex(LibraryStorageError, "^library_unavailable$"):
                self.store.overwrite(item.id, item.revision, self.blank)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(SqliteLibrary(self.path).get(item.id), item)

    def test_failed_commit_keeps_original_state_and_returns_no_success(self):
        before = self.snapshot()
        with patch.object(
            SqliteLibrary, "_before_commit", side_effect=sqlite3.OperationalError("private")
        ):
            with self.assertRaisesRegex(LibraryStorageError, "^library_unavailable$"):
                self.store.create("Candle", SAVED_CATEGORY_ID, self.red)
        self.assertEqual(self.snapshot(), before)

    def test_invalid_and_noop_requests_do_not_advance_any_persisted_state(self):
        category = self.store.add_category("Holiday")
        item = self.store.create("Candle", category.id, self.blank)
        before = self.snapshot()
        self.assertEqual(self.store.rename(item.id, 1, " Candle "), item)
        self.assertEqual(self.store.move(item.id, 1, category.id), item)
        self.assertEqual(self.store.rename_category(category.id, 1, " Holiday "), category)
        self.store.reorder_categories([category.id, SAVED_CATEGORY_ID], self.store.generation)
        self.store.reorder_items(category.id, [item.id], self.store.generation)
        for action in (
            lambda: self.store.rename(item.id, True, "Other"),
            lambda: self.store.delete_category(category.id, 1, True),
            lambda: self.store.delete_category(category.id, 1, self.store.generation),
            lambda: self.store.rename_category(SAVED_CATEGORY_ID, 1, "Other"),
            lambda: self.store.add_category(" saved "),
            lambda: self.store.create("Invalid", category.id, [[1]]),
        ):
            with self.assertRaises(LibraryError):
                action()
            self.assertEqual(self.snapshot(), before)
        for name in (" ", "A" * 81, "\ud800"):
            with self.assertRaises(LibraryNameError):
                self.store.create(name, category.id, self.blank)
        self.assertEqual(self.snapshot(), before)

    def test_delete_restore_name_reuse_and_purge_marker_survive_reopen(self):
        item = self.store.create("Candle", SAVED_CATEGORY_ID, self.red)
        deleted = self.store.delete(item.id, item.revision)
        newer = self.store.create("CANDLE", SAVED_CATEGORY_ID, self.blank)
        restored = SqliteLibrary(self.path).restore(item.id, deleted.revision)
        self.assertEqual(restored.name, "Candle (restored 1)")
        self.assertEqual(
            (restored.id, restored.message, restored.order, restored.captured_utc),
            (item.id, item.message, item.order, item.captured_utc),
        )
        self.assertEqual(self.store.get(newer.id), newer)
        deleted = self.store.delete(restored.id, restored.revision)
        self.store.purge(deleted.id, deleted.revision)
        self.assertEqual(self.rows("SELECT * FROM markers"), [(item.id, deleted.revision + 1)])
        self.assertEqual(self.rows("SELECT count(*) FROM items WHERE id=?", (item.id,)), [(0,)])
        with self.assertRaisesRegex(LibraryError, "item_gone"):
            SqliteLibrary(self.path).restore(item.id, deleted.revision)
        with patch.object(self.store, "new_id", return_value=UUID(item.id)):
            with self.assertRaisesRegex(LibraryError, "identity_collision"):
                self.store.create("Other", SAVED_CATEGORY_ID, self.blank)

    def test_category_group_dispositions_and_restoration_preserve_identity(self):
        category = self.store.add_category("Holiday")
        one = self.store.create("One", category.id, self.red)
        two = self.store.create("Two", category.id, self.blank)
        prior = self.store.delete(one.id, one.revision)
        self.assertEqual(
            self.store.delete_category(category.id, 1, self.store.generation, disposition="delete"),
            1,
        )
        self.assertEqual(self.store.get(prior.id), prior)
        self.assertTrue(self.store.get(two.id).trashed)
        reused = self.store.add_category("HOLIDAY")
        restored = self.store.restore(two.id, self.store.get(two.id).revision)
        self.assertEqual(restored.category_id, category.id)
        self.assertEqual(self.store.get_category(category.id).name, "Holiday (restored 1)")
        self.assertEqual(self.store.get_category(reused.id), reused)
        restored_one = self.store.restore(prior.id, prior.revision)
        self.assertEqual(restored_one.category_id, category.id)
        self.assertEqual(self.store.get_category(category.id).revision, 3)
        LibraryDatabase(self.path).inspect()

    def test_failed_restore_cannot_leave_recreated_category_visible(self):
        category = self.store.add_category("Holiday")
        item = self.store.create("Candle", category.id, self.blank)
        self.store.delete_category(category.id, 1, self.store.generation, disposition="delete")
        before = self.snapshot()
        with patch.object(
            LibraryRecords, "write_item", side_effect=sqlite3.OperationalError("private")
        ):
            with self.assertRaises(LibraryStorageError):
                self.store.restore(item.id, 2)
        self.assertEqual(self.snapshot(), before)
        with self.assertRaisesRegex(LibraryError, "category_missing"):
            self.store.get_category(category.id)

    def test_shared_recovery_vectors_allocate_in_the_actual_sql_namespace(self):
        vectors = json.loads(
            (ROOT / "contracts/spec/test-vectors/library-recovery-v1.json").read_text(
                encoding="utf-8"
            )
        )

        def expand(parts):
            return "".join(text * count for text, count in parts)

        for number, case in enumerate(vectors["cases"]):
            with self.subTest(case=case["id"]):
                path = Path(self.directory.name) / f"recovery-{number}.sqlite3"
                LibraryDatabase(path).create()
                store = SqliteLibrary(path)
                item = store.create(expand(case["name"]), SAVED_CATEGORY_ID, self.blank)
                deleted = store.delete(item.id, 1)
                category = store.add_category("Other")
                for occupied in case["occupied"]:
                    store.create(expand(occupied), category.id, self.red)
                restored = SqliteLibrary(path).restore(item.id, deleted.revision)
                self.assertEqual(restored.name, expand(case["expected"]))
                self.assertEqual(restored.id, item.id)
                self.assertEqual(restored.message, item.message)

    def test_shared_lifecycle_traces_run_against_durable_commands(self):
        vectors = json.loads(
            (ROOT / "contracts/spec/test-vectors/library-categories-v1.json").read_text(
                encoding="utf-8"
            )
        )
        for number, case in enumerate(vectors["cases"]):
            with self.subTest(case=case["id"]):
                path = Path(self.directory.name) / f"lifecycle-{number}.sqlite3"
                LibraryDatabase(path).create()
                store = SqliteLibrary(path)
                aliases = {"saved": SAVED_CATEGORY_ID}
                for action, alias, *args in case["steps"]:
                    if action == "category":
                        aliases[alias] = store.add_category(args[0]).id
                    elif action == "save":
                        aliases[alias] = store.create(args[0], aliases[args[1]], self.blank).id
                    elif action == "renameCategory":
                        store.rename_category(
                            aliases[alias], store.get_category(aliases[alias]).revision, args[0]
                        )
                    elif action == "deleteCategory":
                        store.delete_category(
                            aliases[alias],
                            store.get_category(aliases[alias]).revision,
                            store.generation,
                            disposition=args[0],
                        )
                    elif action in {"delete", "restore"}:
                        item = store.get(aliases[alias])
                        getattr(store, action)(item.id, item.revision)
                    elif action == "orderCategories":
                        store.reorder_categories([aliases[key] for key in alias], store.generation)
                    elif action == "orderItems":
                        store.reorder_items(
                            aliases[alias], [aliases[key] for key in args[0]], store.generation
                        )
                    elif action == "overwrite":
                        item = store.get(aliases[alias])
                        _, backup = store.overwrite(item.id, item.revision, self.red)
                        aliases[args[0]] = backup.id
                    else:
                        self.fail("Unknown shared operation")
                reopened = SqliteLibrary(path)
                self.assertEqual(reopened.generation, case["generation"])
                with closing(sqlite3.connect(path)) as connection:
                    self.assertEqual(
                        connection.execute(
                            "SELECT id,name FROM categories WHERE active=1 ORDER BY position"
                        ).fetchall(),
                        [(aliases[key], name) for key, name in case["categories"]],
                    )
                    for trashed, field in ((0, "active"), (1, "deleted")):
                        self.assertEqual(
                            connection.execute(
                                "SELECT id,name,category_id FROM items WHERE trashed=? ORDER BY rank DESC,id",
                                (trashed,),
                            ).fetchall(),
                            [
                                (aliases[key], name, aliases[category])
                                for key, name, category in case[field]
                            ],
                        )
                LibraryDatabase(path).inspect()

    def test_competing_same_name_creates_cannot_both_commit(self):
        barrier = threading.Barrier(2)

        def attempt():
            store = SqliteLibrary(self.path)
            barrier.wait(timeout=10)
            try:
                return store.create("Race", SAVED_CATEGORY_ID, self.blank)
            except (LibraryError, LibraryStorageError) as error:
                return error

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: attempt(), range(2)))
        successes = [value for value in results if not isinstance(value, Exception)]
        self.assertEqual(len(successes), 1)
        self.assertEqual(self.rows("SELECT count(*) FROM items"), [(1,)])
        self.assertEqual(self.store.generation, 1)
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.store.create("RACE", SAVED_CATEGORY_ID, self.blank)

    def test_frozen_ordinal_names_do_not_use_sqlite_nocase_or_python_casefold(self):
        one = self.store.create("Straße", SAVED_CATEGORY_ID, self.blank)
        two = self.store.create("STRASSE", SAVED_CATEGORY_ID, self.blank)
        self.assertNotEqual(one.id, two.id)
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.store.create("straße", SAVED_CATEGORY_ID, self.blank)

    def test_unknown_old_candidate_is_preserved_not_implicitly_migrated(self):
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("PRAGMA user_version=1")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            self.store.create("Candle", SAVED_CATEGORY_ID, self.blank)
        self.assertEqual(self.path.read_bytes(), before)

    def test_memory_reference_and_sql_mutations_preserve_the_same_records(self):
        identities = iter(UUID(int=index) for index in range(1, 100))
        reference = MemoryLibrary(new_id=lambda: next(identities), now=lambda: NOW)
        for library in (reference, self.store):
            category = library.add_category("Holiday")
            item = library.create("First", category.id, self.red)
            library.rename(item.id, 1, " First renamed ")
            item = library.get(item.id)
            item = library.move(item.id, item.revision, SAVED_CATEGORY_ID)
            replacement, backup = library.overwrite(item.id, item.revision, self.blank)
            library.restore(backup.id, backup.revision)
        for item in reference.items():
            self.assertEqual(self.store.get(item.id), item)
        self.assertEqual(self.store.generation, reference.generation)

    def test_keep_category_members_and_failed_group_commit_are_atomic(self):
        category = self.store.add_category("Holiday")
        one = self.store.create("One", category.id, self.red)
        two = self.store.create("Two", category.id, self.blank)
        deleted = self.store.delete(two.id, 1)
        before = self.snapshot()
        with patch.object(
            SqliteLibrary, "_before_commit", side_effect=sqlite3.OperationalError("private")
        ):
            with self.assertRaises(LibraryStorageError):
                self.store.delete_category(
                    category.id, 1, self.store.generation, disposition="keep"
                )
        self.assertEqual(self.snapshot(), before)
        generation = self.store.generation
        self.assertEqual(
            self.store.delete_category(category.id, 1, generation, disposition="keep"), 1
        )
        moved = self.store.get(one.id)
        self.assertEqual((moved.category_id, moved.revision), (SAVED_CATEGORY_ID, 2))
        self.assertEqual(
            (moved.message, moved.captured_utc, moved.order),
            (one.message, one.captured_utc, one.order),
        )
        self.assertEqual(self.store.get(two.id), deleted)
        self.assertEqual(self.store.generation, generation + 1)

    def test_stale_invalid_ordering_and_unknown_members_cannot_partially_commit(self):
        category = self.store.add_category("Holiday")
        one = self.store.create("One", category.id, self.blank)
        two = self.store.create("Two", category.id, self.red)
        before = self.snapshot()
        for action in (
            lambda: self.store.reorder_categories(
                [SAVED_CATEGORY_ID, category.id], self.store.generation
            ),
            lambda: self.store.reorder_categories(
                [str(UUID(int=700)), SAVED_CATEGORY_ID], self.store.generation
            ),
            lambda: self.store.reorder_categories(
                [category.id, SAVED_CATEGORY_ID], self.store.generation - 1
            ),
            lambda: self.store.reorder_items(category.id, [one.id, one.id], self.store.generation),
            lambda: self.store.reorder_items(category.id, [one.id], self.store.generation),
            lambda: self.store.reorder_items(
                category.id, [one.id, str(UUID(int=701))], self.store.generation
            ),
            lambda: self.store.reorder_items(category.id, [two.id, one.id], True),
            lambda: self.store.delete_category(
                category.id, 1, self.store.generation - 1, disposition="delete"
            ),
        ):
            with self.assertRaises(LibraryError):
                action()
            self.assertEqual(self.snapshot(), before)

    def test_competing_overwrites_create_exactly_one_prior_version(self):
        item = self.store.create("Candle", SAVED_CATEGORY_ID, self.blank)
        barrier = threading.Barrier(2)

        def attempt():
            store = SqliteLibrary(self.path)
            barrier.wait(timeout=10)
            try:
                return store.overwrite(item.id, 1, self.red)
            except (LibraryError, LibraryStorageError) as error:
                return error

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: attempt(), range(2)))
        successes = [value for value in results if not isinstance(value, Exception)]
        self.assertEqual(len(successes), 1)
        replacement, backup = successes[0]
        self.assertEqual(backup.message, self.blank)
        self.assertEqual(self.store.get(item.id), replacement)
        self.assertEqual(self.rows("SELECT count(*) FROM items WHERE trashed=1"), [(1,)])
        self.assertEqual(self.store.generation, 2)

    def test_coherent_backup_reopens_actual_records_categories_and_markers(self):
        category = self.store.add_category("Holiday")
        item = self.store.create("Candle", category.id, self.red)
        replacement, backup = self.store.overwrite(item.id, 1, self.blank)
        removed = self.store.create("Remove", SAVED_CATEGORY_ID, self.red)
        removed = self.store.delete(removed.id, 1)
        self.store.purge(removed.id, removed.revision)
        destination = Path(self.directory.name) / "verified-backup.sqlite3"
        LibraryDatabase(self.path).backup(destination)
        reopened = SqliteLibrary(destination)
        self.assertEqual(reopened.get(item.id), replacement)
        self.assertEqual(reopened.get(backup.id), backup)
        self.assertEqual(reopened.get_category(category.id), category)
        self.assertEqual(reopened.generation, self.store.generation)
        with self.assertRaisesRegex(LibraryError, "item_gone"):
            reopened.get(removed.id)

    def test_invalid_persisted_payload_fails_without_replacing_it_with_blank(self):
        item = self.store.create("Candle", SAVED_CATEGORY_ID, self.red)
        self.rows("UPDATE items SET payload='{}' WHERE id=?", (item.id,))
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.store.get(item.id)
        self.assertEqual(self.snapshot(), before)

    def test_frozen_name_comparison_vectors_go_through_the_sql_namespace(self):
        vectors = json.loads(
            (ROOT / "contracts/spec/test-vectors/library-naming-v1.json").read_text(
                encoding="utf-8"
            )
        )
        for index, case in enumerate(vectors["comparisons"]):
            with self.subTest(case=case["id"]):
                path = Path(self.directory.name) / f"names-{index}.sqlite3"
                LibraryDatabase(path).create()
                store = SqliteLibrary(path)
                category = store.add_category("Other")
                original = store.create(case["left"], SAVED_CATEGORY_ID, self.blank)
                if case["equal"]:
                    with self.assertRaisesRegex(LibraryError, "duplicate_name"):
                        store.create(case["right"], category.id, self.red)
                else:
                    other = store.create(case["right"], category.id, self.red)
                    self.assertEqual(store.get(other.id), other)
                self.assertEqual(store.get(original.id), original)

    def test_invalid_clock_and_identity_factory_cannot_publish_partial_state(self):
        item = self.store.create("Candle", SAVED_CATEGORY_ID, self.red)
        before = self.snapshot()
        with patch.object(self.store, "now", return_value=datetime(2026, 1, 1)):
            with self.assertRaisesRegex(LibraryError, "invalid_clock"):
                self.store.overwrite(item.id, 1, self.blank)
        with patch.object(self.store, "new_id", return_value=UUID(item.id)):
            with self.assertRaisesRegex(LibraryError, "identity_collision"):
                self.store.overwrite(item.id, 1, self.blank)
        self.assertEqual(self.snapshot(), before)
