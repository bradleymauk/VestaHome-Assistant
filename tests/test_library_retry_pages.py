"""Offline retry/lost-reply and paging contracts in disposable SQLite stores."""

import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_pages import PageCursor
from custom_components.vestahome.library_receipts import ORDER_IDS, RECEIPT_WINDOW
from custom_components.vestahome.library_repository import SqliteLibrary


class RetryPageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "library.sqlite3"
        LibraryDatabase(self.path).create()
        self.store = SqliteLibrary(self.path)
        self.blank = LogicalMessage.blank()

    def create(self, name):
        return self.store.create(name, SAVED_CATEGORY_ID, self.blank)

    def rows(self, sql):
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            return connection.execute(sql).fetchall()

    def test_lost_commit_reply_reopen_reconciles_and_never_creates_twice(self):
        args = ("create", "Private candle", SAVED_CATEGORY_ID, self.blank)
        token = self.store.prepare(*args)
        self.assertIsNone(self.store.reconcile(token))
        with patch.object(self.store, "_after_commit", side_effect=OSError("synthetic")):
            with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                self.store.execute(token, *args)
        reopened = SqliteLibrary(self.path)
        result = reopened.execute(token, *args)
        self.assertEqual(result, reopened.reconcile(token))
        self.assertEqual(result.generation, 1)
        self.assertEqual(len(self.rows("SELECT id FROM items")), 1)
        self.assertEqual(reopened.get(result.references[0][0]).name, "Private candle")
        self.assertNotIn("Private", repr(result))
        self.assertNotIn("Private", str(self.rows("SELECT result FROM receipts")))

    def test_overwrite_receipt_retains_original_outcome_after_later_delete_and_purge(self):
        item = self.create("Candle")
        args = ("overwrite", item.id, item.revision, self.blank)
        token = self.store.prepare(*args)
        first = self.store.execute(token, *args)
        self.assertEqual(len(first.references), 2)
        deleted = self.store.delete(item.id, first.references[0][1])
        self.store.purge(item.id, deleted.revision)
        self.assertEqual(self.store.execute(token, *args), first)
        self.assertEqual(len(self.rows("SELECT id FROM items")), 1)
        self.assertEqual(len(self.rows("SELECT id FROM markers")), 1)

    def test_rollback_leaves_pending_receipt_retryable(self):
        args = ("create", "Candle", SAVED_CATEGORY_ID, self.blank)
        token = self.store.prepare(*args)
        with patch.object(self.store, "_before_commit", side_effect=OSError("synthetic")):
            with self.assertRaises(LibraryStorageError):
                self.store.execute(token, *args)
        self.assertIsNone(self.store.reconcile(token))
        self.assertEqual(self.store.generation, 0)
        self.assertEqual(self.store.execute(token, *args).generation, 1)

    def test_same_token_concurrent_execution_commits_once(self):
        args = ("create", "Candle", SAVED_CATEGORY_ID, self.blank)
        token = self.store.prepare(*args)
        barrier = threading.Barrier(2)

        def execute():
            barrier.wait()
            return SqliteLibrary(self.path).execute(token, *args)

        with ThreadPoolExecutor(max_workers=2) as pool:
            one, two = pool.submit(execute), pool.submit(execute)
            self.assertEqual(one.result(), two.result())
        self.assertEqual(self.store.generation, 1)

    def test_mismatch_invalid_tokens_and_request_bounds_do_not_mutate(self):
        args = ("create", "Candle", SAVED_CATEGORY_ID, self.blank)
        token = self.store.prepare(*args)
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            self.store.execute(token, "create", "Other", SAVED_CATEGORY_ID, self.blank)
        for invalid in (
            replace(token, nonce=str(uuid4())),
            replace(token, sequence=True),
            replace(token, sequence=2**80),
            replace(token, collection_id=str(uuid4())),
        ):
            with self.assertRaises(LibraryError):
                self.store.reconcile(invalid)
        for command, arguments in (
            ("__class__", ()),
            ("create", ("x" * 321, SAVED_CATEGORY_ID, self.blank)),
            ("reorder_categories", ([str(uuid4())] * (ORDER_IDS + 1), 0)),
            ("delete", (str(uuid4()), True)),
        ):
            with self.assertRaises(LibraryError):
                self.store.prepare(command, *arguments)
        self.assertEqual(self.store.generation, 0)

    def test_bounded_reservations_expire_both_pending_and_committed_without_replay(self):
        args = ("create", "Candle", SAVED_CATEGORY_ID, self.blank)
        pending = self.store.prepare(*args)
        committed = self.store.prepare(*args)
        self.store.execute(committed, *args)
        for _ in range(RECEIPT_WINDOW):
            self.store.prepare("add_category", "Unused")
        self.assertEqual(len(self.rows("SELECT sequence FROM receipts")), RECEIPT_WINDOW)
        for token in (pending, committed):
            with self.assertRaisesRegex(LibraryError, "operation_expired"):
                self.store.execute(token, *args)
        self.assertEqual(self.store.generation, 1)

    def test_receipted_noop_and_category_count_results(self):
        item = self.create("Candle")
        args = ("rename", item.id, item.revision, item.name)
        result = self.store.execute(self.store.prepare(*args), *args)
        self.assertEqual(result.generation, 1)
        category = self.store.add_category("Birthday")
        self.store.move(item.id, item.revision, category.id)
        args = ("delete_category", category.id, category.revision, self.store.generation)
        token = self.store.prepare(*args, disposition="keep")
        result = self.store.execute(token, *args, disposition="keep")
        self.assertEqual(result.affected, 1)
        self.assertEqual(self.store.execute(token, *args, disposition="keep"), result)

    def test_pages_stable_order_payload_free_and_saved_last(self):
        items = [self.create(f"Item {index}") for index in range(7)]
        cursor, found = None, []
        while True:
            page = self.store.page_items(limit=2, cursor=cursor)
            found.extend(entry.id for entry in page.entries)
            self.assertTrue(all(not hasattr(entry, "message") for entry in page.entries))
            cursor = page.next_cursor
            if cursor is None:
                break
        self.assertEqual(found, [item.id for item in reversed(items)])
        for name in ("A", "B", "C"):
            self.store.add_category(name)
        first = self.store.page_categories(limit=2)
        second = self.store.page_categories(limit=2, cursor=first.next_cursor)
        self.assertEqual(
            [entry.name for entry in first.entries + second.entries], ["A", "B", "C", "Saved"]
        )
        self.assertIsNone(second.next_cursor)

    def test_changed_generation_scope_collection_and_malformed_cursor_rejected(self):
        self.create("One")
        self.create("Two")
        cursor = self.store.page_items(limit=1).next_cursor
        for invalid in (
            replace(cursor, collection_id=str(uuid4())),
            replace(cursor, position=True),
            replace(cursor, generation=True),
            PageCursor(cursor.collection_id, 2, ("wrong",), 1, str(uuid4())),
        ):
            with self.assertRaises(LibraryError):
                self.store.page_items(cursor=invalid)
        with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
            self.store.page_items(trashed=True, cursor=cursor)
        self.create("Three")
        with self.assertRaisesRegex(LibraryError, "stale_page"):
            self.store.page_items(cursor=cursor)
        for size in (True, 0, 65, "2"):
            with self.assertRaisesRegex(LibraryError, "invalid_page"):
                self.store.page_items(limit=size)

    def test_category_deleted_filters_and_equal_rank_tiebreak(self):
        category = self.store.add_category("Birthday")
        one = self.store.create("One", category.id, self.blank)
        two = self.store.create("Two", category.id, self.blank)
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("UPDATE items SET rank=1")
        first = self.store.page_items(category_id=category.id, limit=1)
        second = self.store.page_items(category_id=category.id, limit=1, cursor=first.next_cursor)
        self.assertEqual([first.entries[0].id, second.entries[0].id], sorted([one.id, two.id]))
        self.store.delete(one.id, one.revision)
        self.assertEqual(
            [entry.id for entry in self.store.page_items(trashed=True).entries], [one.id]
        )
        self.assertEqual(
            [entry.id for entry in self.store.page_items(category_id=category.id).entries], [two.id]
        )

    def test_backup_preserves_receipt_and_pending_identity(self):
        args = ("create", "Candle", SAVED_CATEGORY_ID, self.blank)
        token = self.store.prepare(*args)
        result = self.store.execute(token, *args)
        pending = self.store.prepare("add_category", "Unused")
        backup = self.path.with_name("backup.sqlite3")
        LibraryDatabase(self.path).backup(backup)
        copy = SqliteLibrary(backup)
        self.assertEqual(copy.reconcile(token), result)
        self.assertIsNone(copy.reconcile(pending))

    def test_pending_failed_validation_and_equivalent_keyword_request(self):
        args = ("create", "Candle", SAVED_CATEGORY_ID, self.blank)
        token = self.store.prepare(*args)
        item = self.create("Candle")
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.store.execute(token, *args)
        self.assertIsNone(self.store.reconcile(token))
        self.store.delete(item.id, item.revision)
        result = self.store.execute(
            token, "create", name="Candle", category_id=SAVED_CATEGORY_ID, message=self.blank
        )
        self.assertEqual(result, self.store.reconcile(token))

    def test_all_remaining_commands_reconcile_without_reexecution(self):
        def run(command, *args, **kwargs):
            token = self.store.prepare(command, *args, **kwargs)
            first = self.store.execute(token, command, *args, **kwargs)
            self.assertEqual(self.store.execute(token, command, *args, **kwargs), first)
            return first

        category = run("add_category", "Birthday").references[0]
        category = run("rename_category", *category, "Holiday").references[0]
        run("reorder_categories", [category[0], SAVED_CATEGORY_ID], self.store.generation)
        item = run("create", "Candle", SAVED_CATEGORY_ID, self.blank).references[0]
        item = run("move", *item, category[0]).references[0]
        run("reorder_items", category[0], [item[0]], self.store.generation)
        item = run("delete", *item).references[0]
        item = run("restore", *item).references[0]
        item = run("delete", *item).references[0]
        self.assertEqual(run("purge", *item).references, ())

    def test_off_loop_guard_precedes_request_serialization(self):
        # A real Windows loop creates sockets, forbidden by the foundation gate.
        with (
            patch("asyncio.get_running_loop", return_value=object()),
            patch(
                "custom_components.vestahome.library_receipts.request",
                side_effect=AssertionError("serialized on loop"),
            ),
        ):
            for operation in (
                lambda: self.store.prepare("add_category", "A"),
                lambda: self.store.execute(None, "add_category", "A"),
            ):
                with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                    operation()

    def test_pages_do_not_decode_payloads_and_reject_oversized_metadata(self):
        self.create("Candle")
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("UPDATE items SET payload='invalid'")
        self.assertEqual(self.store.page_items().entries[0].name, "Candle")
        self.assertEqual(self.store.page_categories(include_counts=True).counts.active, 1)
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("UPDATE items SET name=?", ("X" * 100000,))
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.store.page_items()

    def test_counted_category_pages_track_lifecycle_and_include_removed_category_archives(self):
        empty = self.store.add_category("Empty")
        category = self.store.add_category("Birthday")
        item = self.store.create("Candle", category.id, self.blank)
        self.create("Saved item")
        generation = self.store.generation
        first = self.store.page_categories(limit=1, include_counts=True)
        self.assertEqual(first.generation, generation)
        self.assertEqual(first.entries[0].id, empty.id)
        self.assertEqual(first.entries[0].active_count, 0)
        self.assertEqual(
            (first.counts.active, first.counts.deleted, first.counts.saved_active), (2, 0, 1)
        )
        second = self.store.page_categories(limit=1, cursor=first.next_cursor, include_counts=True)
        self.assertEqual((second.entries[0].id, second.entries[0].active_count), (category.id, 1))
        self.store.delete_category(category.id, category.revision, generation, disposition="delete")
        with self.assertRaisesRegex(LibraryError, "stale_page"):
            self.store.page_categories(cursor=first.next_cursor, include_counts=True)
        current = self.store.page_categories(include_counts=True)
        self.assertEqual((current.counts.active, current.counts.deleted), (1, 1))
        self.assertNotIn(category.id, [entry.id for entry in current.entries])
        deleted = self.store.get(item.id)
        self.store.restore(deleted.id, deleted.revision)
        restored = self.store.page_categories(include_counts=True)
        self.assertEqual((restored.counts.active, restored.counts.deleted), (2, 0))
        self.assertEqual(
            next(entry.active_count for entry in restored.entries if entry.id == category.id), 1
        )
        self.assertIsNone(self.store.page_categories().counts)

    def test_counted_pages_cannot_read_item_payloads_or_write_the_store(self):
        self.create("Candle")
        original_connect = self.store.database._connect

        def guarded(*args, **kwargs):
            connection = original_connect(*args, **kwargs)

            def authorize(action, table, column, _database, _trigger):
                if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE):
                    return sqlite3.SQLITE_DENY
                if action == sqlite3.SQLITE_READ and table == "items" and column == "payload":
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK

            connection.set_authorizer(authorize)
            return connection

        with patch.object(self.store.database, "_connect", side_effect=guarded):
            page = self.store.page_categories(include_counts=True)
        self.assertEqual(page.counts.active, 1)
        self.assertEqual(page.entries[0].active_count, 1)
