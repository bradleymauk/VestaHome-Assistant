"""Bounded admission preserves exact indexes and deadlines on disposable data."""

import sqlite3
import unittest

from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain.hashtags import HashtagSet
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_tag_records import validate_item_tags


class TagValidationBatchTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.addCleanup(self.connection.close)
        self.connection.executescript(
            "CREATE TABLE item_tags(id TEXT PRIMARY KEY,payload TEXT);"
            "CREATE TABLE item_tag_keys(id TEXT,tag_key TEXT,display TEXT);"
            "CREATE TABLE catalog_overlays(replacement_id TEXT);"
        )
        tags = HashtagSet(("Straße", "Work"))
        self.connection.executemany(
            "INSERT INTO item_tags VALUES(?,?)", ((str(i), tags.to_json()) for i in range(130))
        )
        self.connection.executemany(
            "INSERT INTO item_tag_keys VALUES(?,?,?)",
            ((str(i), tag.key, tag.display) for i in range(130) for tag in tags.tags),
        )
        self.records = ConnectedRecords(self.connection, 0)

    def validate(self):
        validate_item_tags(self.records, lambda: None)

    def test_three_batches_are_read_only_and_bound_index_queries(self):
        statements = []
        self.connection.set_trace_callback(statements.append)
        self.connection.execute("PRAGMA query_only=ON")
        self.validate()
        self.assertEqual(sum("SELECT id,tag_key,display" in sql for sql in statements), 3)
        self.assertEqual(sum("SELECT 1 FROM sqlite_schema" in sql for sql in statements), 1)
        self.assertEqual(sum("SELECT 1 FROM catalog_overlays" in sql for sql in statements), 3)

    def test_corrupt_last_batch_index_is_refused(self):
        self.connection.execute("DELETE FROM item_tag_keys WHERE id='129'")
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.validate()

    def test_extra_index_and_protected_catalog_tags_are_refused(self):
        self.connection.execute("INSERT INTO item_tag_keys VALUES('129','extra','extra')")
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.validate()
        self.connection.execute("DELETE FROM item_tag_keys WHERE tag_key='extra'")
        self.connection.execute("INSERT INTO catalog_overlays VALUES('129')")
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.validate()

    def test_deadline_is_checked_during_index_scan(self):
        calls = 0

        def deadline():
            nonlocal calls
            calls += 1
            if calls == 30:
                raise TimeoutError("synthetic deadline")

        with self.assertRaisesRegex(TimeoutError, "synthetic deadline"):
            validate_item_tags(self.records, deadline)
        self.validate()

    def test_empty_tags_need_no_catalog_reads_and_missing_catalog_is_supported(self):
        self.connection.execute("UPDATE item_tags SET payload='[]'")
        self.connection.execute("DELETE FROM item_tag_keys")
        self.connection.execute("DROP TABLE catalog_overlays")
        statements = []
        self.connection.set_trace_callback(statements.append)
        self.validate()
        self.assertFalse(
            any("sqlite_schema" in sql or "catalog_overlays" in sql for sql in statements)
        )
