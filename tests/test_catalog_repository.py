"""Temporary-file catalog receipts, lost replies and metadata-only combined pages."""

import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from threading import Barrier
from unittest.mock import patch

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_receipts import RECEIPT_WINDOW
from custom_components.vestahome.library_repository import SqliteLibrary


class CatalogRepositoryTests(CatalogMutationFixture, unittest.TestCase):
    def store(self, path):
        store = CatalogRepository(path, self.text, new_id=self.new_id, now=self.now)
        store.validate_startup()
        return store

    def run_command(self, store, command, *args, **kwargs):
        token = store.prepare(command, *args, **kwargs)
        return store.execute(token, command, *args, **kwargs)

    def walk(self, store, **kwargs):
        result, cursor = [], None
        while True:
            page = store.page_items(limit=2, cursor=cursor, **kwargs)
            result.extend(page.entries)
            cursor = page.next_cursor
            if cursor is None:
                return result

    def test_explicit_startup_rejects_other_schemas_and_invalid_candidates_unchanged(self):
        path = self.fresh()
        store = CatalogRepository(path, self.text)
        before = path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "catalog_startup_required"):
            store.page_items()
        self.assertEqual(path.read_bytes(), before)
        store.validate_startup()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            SqliteLibrary(path).validate_startup()
        old = self.root / "old.sqlite3"
        LibraryDatabase(old).create()
        before = old.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            CatalogRepository(old, self.text).validate_startup()
        self.assertEqual(old.read_bytes(), before)
        self.corrupt(path, "UPDATE catalog_state SET revision=2")
        before = path.read_bytes()
        with self.assertRaises(LibraryStorageError):
            store.validate_startup()
        with self.assertRaisesRegex(LibraryStorageError, "catalog_startup_required"):
            store.page_items()
        self.assertEqual(path.read_bytes(), before)

    def test_lost_replacement_and_overwrite_reply_replays_without_duplicate_users(self):
        path = self.fresh()
        store = self.store(path)
        for color, expected_count in (("Blue", 1), ("Red", 2)):
            review = store.review_original(CANDLE)
            token = store.prepare("replace_original", review, board(color))
            self.assertIsNone(store.reconcile(token))
            with patch.object(store, "_after_commit", side_effect=OSError("synthetic lost reply")):
                with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                    store.execute(token, "replace_original", review, board(color))
            store = self.store(path)
            result = store.reconcile(token)
            before = path.read_bytes()
            self.assertEqual(store.execute(token, "replace_original", review, board(color)), result)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(len(self.users(path)), expected_count)
            self.assertEqual(store.get(result.references[0][0]).message, board(color))
            self.inspect(path)
        with closing(sqlite3.connect(path)) as connection:
            rows = connection.execute("SELECT result FROM receipts").fetchall()
        self.assertNotIn("Candle", repr(rows))
        self.assertNotIn("Red", repr(rows))
        self.assertNotIn("Candle", repr(result))

    def test_failed_commit_keeps_pending_token_and_no_partial_archive(self):
        path = self.fresh()
        store = self.store(path)
        self.run_command(store, "replace_original", store.review_original(CANDLE), board("Blue"))
        review = store.review_original(CANDLE)
        token = store.prepare("replace_original", review, board("Red"))
        before = path.read_bytes()
        with patch.object(store, "_before_commit", side_effect=OSError("synthetic commit failure")):
            with self.assertRaises(LibraryStorageError):
                store.execute(token, "replace_original", review, board("Red"))
        self.assertEqual(path.read_bytes(), before)
        self.assertIsNone(store.reconcile(token))
        result = store.execute(token, "replace_original", review, board("Red"))
        self.assertEqual(len(result.references), 2)
        self.assertEqual(len(self.users(path)), 2)
        self.inspect(path)

    def test_token_binds_captured_preview_draft_and_command_without_writes(self):
        path = self.fresh()
        store = self.store(path)
        review = store.review_original(CANDLE)
        token = store.prepare("replace_original", review, board("Blue"))
        before = path.read_bytes()
        for changed_review, message in (
            (review, board("Red")),
            (replace(review, message=board("Red")), board("Blue")),
        ):
            with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                store.execute(token, "replace_original", changed_review, message)
            self.assertEqual(path.read_bytes(), before)
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            store.execute(token, "hide_original", CANDLE, 1, 0)
        self.assertEqual(path.read_bytes(), before)
        self.assertIsNone(store.reconcile(token))

    def test_original_receipt_references_validate_and_noops_keep_generation(self):
        path = self.fresh()
        store = self.store(path)
        one = self.run_command(store, "hide_original", CANDLE, 1, 0)
        self.assertEqual(one.references, ((CANDLE, 2),))
        two = self.run_command(store, "hide_original", CANDLE, 2, 1)
        self.assertEqual((one.generation, two.generation), (1, 1))
        self.inspect(path)
        self.run_command(store, "restore_original", CANDLE, 2, 1)
        self.assertEqual(self.store(path).page_categories(include_counts=True).counts.active, 30)

    def test_same_token_competing_execution_returns_one_committed_outcome(self):
        path = self.fresh()
        store, other = self.store(path), self.store(path)
        review = store.review_original(CANDLE)
        token = store.prepare("replace_original", review, board("Blue"))
        barrier = Barrier(2)

        def execute(owner):
            barrier.wait(timeout=5)
            return owner.execute(token, "replace_original", review, board("Blue"))

        with ThreadPoolExecutor(max_workers=2) as pool:
            one, two = pool.submit(execute, store), pool.submit(execute, other)
            self.assertEqual(one.result(timeout=10), two.result(timeout=10))
        self.assertEqual(len(self.users(path)), 1)
        self.inspect(path)

    def test_expired_token_cannot_replay_or_create_and_bad_requests_reserve_nothing(self):
        path = self.fresh()
        store = self.store(path)
        token = store.prepare("hide_original", CANDLE, 1, 0)
        for _ in range(RECEIPT_WINDOW):
            store.prepare("hide_original", CANDLE, 1, 0)
        before = path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "operation_expired"):
            store.execute(token, "hide_original", CANDLE, 1, 0)
        for action in (
            lambda: store.prepare("not_a_command"),
            lambda: store.prepare("hide_original", CANDLE, True, 0),
            lambda: store.prepare("replace_original", object(), board("Red")),
            lambda: store.prepare("reorder_items", SAVED_CATEGORY_ID, [CANDLE] * 5001, 0),
        ):
            with self.assertRaises(LibraryError):
                action()
        self.assertEqual(path.read_bytes(), before)
        self.inspect(path)

    def test_combined_pages_counts_and_purged_original_exclusion(self):
        path = self.fresh()
        store = self.store(path)
        self.assertEqual(len(self.walk(store)), 30)
        review = store.review_original(CANDLE)
        result = self.run_command(store, "replace_original", review, board("Blue"))
        visible = self.walk(store)
        self.assertEqual(len(visible), 30)
        self.assertNotIn(CANDLE, [entry.id for entry in visible])
        self.assertEqual(sum(not entry.is_original for entry in visible), 1)
        deleted = self.walk(store, trashed=True)
        self.assertEqual([(entry.id, entry.is_original) for entry in deleted], [(CANDLE, True)])
        counts = store.page_categories(include_counts=True).counts
        self.assertEqual((counts.active, counts.deleted), (30, 1))
        original, overlay = store.get_original(CANDLE)
        self.assertEqual(original.message, review.message)
        self.assertEqual(overlay.replacement_id, result.references[0][0])
        self.run_command(store, "purge_original", CANDLE, overlay.revision, result.generation)
        self.assertEqual(self.walk(store, trashed=True), [])
        self.assertEqual(store.page_categories(include_counts=True).counts.deleted, 0)
        self.inspect(path)

    def test_page_cursor_scope_generation_and_category_paging(self):
        path = self.fresh()
        store = self.store(path)
        first = store.page_items(limit=1)
        with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
            store.page_items(trashed=True, cursor=first.next_cursor)
        categories, cursor = [], None
        while True:
            page = store.page_categories(limit=2, cursor=cursor, include_counts=True)
            categories.extend(page.entries)
            cursor = page.next_cursor
            if cursor is None:
                break
        self.assertEqual((len(categories), categories[-1].id), (8, SAVED_CATEGORY_ID))
        self.assertEqual(sum(entry.active_count for entry in categories), 30)
        self.run_command(store, "hide_original", CANDLE, 1, 0)
        with self.assertRaisesRegex(LibraryError, "stale_page"):
            store.page_items(cursor=first.next_cursor)
        for limit in (True, 0, 65):
            with self.assertRaises(LibraryError):
                store.page_items(limit=limit)

    def test_metadata_pages_never_read_sql_payload_columns(self):
        path = self.fresh()
        store = self.store(path)
        self.run_command(store, "replace_original", store.review_original(CANDLE), board("Blue"))
        connect = LibraryDatabase._connect

        def guarded(database, *, readonly):
            connection = connect(database, readonly=readonly)

            def authorize(action, table, column, _database, _source):
                if action == sqlite3.SQLITE_READ and column == "payload":
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK

            connection.set_authorizer(authorize)
            return connection

        with patch.object(LibraryDatabase, "_connect", guarded):
            self.assertEqual(len(self.walk(store)), 30)
            self.assertEqual(len(self.walk(store, trashed=True)), 1)
            self.assertEqual(store.page_categories(include_counts=True).counts.active, 30)

    def test_removed_category_archives_remain_in_global_counts_and_can_be_paged(self):
        path = self.fresh()
        store = self.store(path)
        original, _ = store.get_original(CANDLE)
        birthday = original.category_id
        self.run_command(store, "replace_original", store.review_original(CANDLE), board("Blue"))
        self.run_command(store, "create", "User", birthday, board("Red"))
        prior = self.run_command(store, "create", "Prior", birthday, board("White"))
        self.run_command(store, "delete", *prior.references[0])
        generation = store.page_items().generation
        self.run_command(store, "delete_category", birthday, 1, generation, disposition="delete")
        page = store.page_categories(include_counts=True)
        self.assertNotIn(birthday, [entry.id for entry in page.entries])
        self.assertEqual((page.counts.active, page.counts.deleted), (27, 6))
        self.assertEqual(len(self.walk(store, category_id=birthday, trashed=True)), 6)
        self.assertEqual(self.walk(store, category_id=birthday), [])
        self.store(path)

    def test_failed_read_only_startup_and_default_command_allowlist_never_enable_candidate(self):
        path = self.fresh()
        before = path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "invalid_operation"):
            SqliteLibrary(path).prepare("hide_original", CANDLE, 1, 0)
        with patch("asyncio.get_running_loop", return_value=object()):
            with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                CatalogRepository(path, self.text).validate_startup()
        self.assertEqual(path.read_bytes(), before)
