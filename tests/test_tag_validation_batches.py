"""Validate and update authoritative Board tag rows on disposable data."""

import sqlite3
import unittest

from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain.hashtags import HashtagSet
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_tag_records import (
    read_board_tags,
    validate_item_tags,
    write,
)


class TagValidationBatchTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.addCleanup(self.connection.close)
        self.connection.executescript(
            "CREATE TABLE item_tag_keys(id TEXT,tag_key TEXT,display TEXT,slot INTEGER,"
            "PRIMARY KEY(id,tag_key),UNIQUE(id,slot));"
            "CREATE TABLE catalog_overlays(replacement_id TEXT);"
        )
        tags = HashtagSet(("Straße", "Work"))
        self.connection.executemany(
            "INSERT INTO item_tag_keys VALUES(?,?,?,?)",
            (
                (str(i), tag.key, tag.display, slot)
                for i in range(130)
                for slot, tag in enumerate(tags.tags)
            ),
        )
        self.records = ConnectedRecords(self.connection, 0)

    def validate(self):
        validate_item_tags(self.records, lambda: None)

    def test_streamed_scan_uses_one_read_with_no_per_board_queries(self):
        statements = []
        self.connection.set_trace_callback(statements.append)
        self.connection.execute("PRAGMA query_only=ON")
        self.validate()
        self.assertEqual(sum(sql.startswith("SELECT") for sql in statements), 1)

    def test_corrupt_key_is_refused(self):
        self.connection.execute(
            "UPDATE item_tag_keys SET tag_key='wrong' WHERE id='129' AND slot=1"
        )
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.validate()

    def test_more_than_five_rows_and_protected_catalog_tags_are_refused(self):
        self.connection.executemany(
            "INSERT INTO item_tag_keys VALUES('129',?,?,?)",
            ((f"tag{i}", f"Tag{i}", i) for i in range(2, 6)),
        )
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.validate()
        self.connection.execute("DELETE FROM item_tag_keys WHERE id='129' AND slot>=2")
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

    def test_edits_only_write_changed_tag_rows_and_reuse_open_slots(self):
        statements = []
        self.connection.set_trace_callback(statements.append)

        def changes():
            return [sql for sql in statements if sql.startswith(("UPDATE", "INSERT", "DELETE"))]

        write(self.records, "129", HashtagSet(("Straße", "Work")))
        self.assertEqual(changes(), [])
        write(self.records, "129", HashtagSet(("Straße", "WORK", "Test")))
        self.assertEqual([sql.split()[0] for sql in changes()], ["UPDATE", "INSERT"])
        self.assertEqual(
            read_board_tags(self.connection, "129").display, ("Straße", "Test", "WORK")
        )
        statements.clear()
        write(self.records, "129", HashtagSet(("Straße", "Test", "Next")))
        self.assertEqual([sql.split()[0] for sql in changes()], ["DELETE", "INSERT"])
        self.assertEqual(
            self.connection.execute(
                "SELECT slot FROM item_tag_keys WHERE id='129' AND tag_key='next'"
            ).fetchone(),
            (1,),
        )
        self.validate()
