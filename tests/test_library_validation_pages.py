"""Startup metadata pages preserve exact values and cover sparse SQLite rowids."""

import sqlite3
import unittest
from contextlib import closing

from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_validation_pages import metadata_rows


class ValidationMetadataPagesTests(unittest.TestCase):
    def test_pages_preserve_exact_values_at_both_rowid_limits(self):
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("CREATE TABLE metadata (identity TEXT, revision INTEGER) STRICT")
            rowids = (-(2**63), *range(-129, 128, 2), 2**63 - 1)
            connection.executemany(
                "INSERT INTO metadata(rowid,identity,revision) VALUES(?,?,?)",
                ((rowid, None if rowid % 2 else '©"\u0000', rowid) for rowid in rowids),
            )
            expected = connection.execute("SELECT * FROM metadata ORDER BY rowid").fetchall()
            actual = list(metadata_rows(connection, "metadata", ("identity", "revision")))
        self.assertEqual([tuple(row) for row in actual], expected)

    def test_empty_and_malformed_pages(self):
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("CREATE TABLE metadata (value ANY) STRICT")
            self.assertEqual(list(metadata_rows(connection, "metadata", ("value",))), [])
            for value in ("x" * 4097, b"a", 1.25):
                with self.subTest(type=type(value)):
                    connection.execute("DELETE FROM metadata")
                    connection.execute("INSERT INTO metadata VALUES(?)", (value,))
                    with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                        list(metadata_rows(connection, "metadata", ("value",)))
