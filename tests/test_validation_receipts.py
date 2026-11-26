"""Paired receipt reference admission over disposable SQLite, never owner data."""

import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from custom_components.vestahome import library_validation
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_validation_receipts import validate_references
from tools.delete_latency_probe import Fixture


def point_references(connection, references, version, check):
    tables = ("categories", "items", "markers", "rotations", "rotation_categories")
    if version >= 5:
        tables += ("catalog_overlays",)
    for identity, revision in references:
        check()
        row = connection.execute(
            " UNION ALL ".join(f"SELECT revision FROM {table} WHERE id=?" for table in tables),
            (identity,) * len(tables),
        ).fetchone()
        if row is None or row[0] < revision:
            raise LibraryStorageError("invalid_library_store")


def complete_receipts(fixture):
    with closing(fixture.repository.database._connect(readonly=False)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        generation = connection.execute("SELECT generation FROM collection").fetchone()[0]
        sequences = connection.execute("SELECT sequence FROM receipts ORDER BY sequence").fetchall()
        for index, (sequence,) in enumerate(sequences):
            identities = [fixture.ids[(index * 2 + offset) % len(fixture.ids)] for offset in (0, 1)]
            payload = json.dumps(
                [generation, [[identity, 1] for identity in identities], None],
                separators=(",", ":"),
            )
            connection.execute("UPDATE receipts SET result=? WHERE sequence=?", (payload, sequence))
        connection.execute("COMMIT")


class ValidationReceiptTests(unittest.TestCase):
    def test_full_retained_window_keeps_identical_admission_and_batches_references(self):
        fixture = Fixture(128)
        complete_receipts(fixture)
        queries = []
        real = validate_references

        def counted(connection, references, version, check):
            queries.append(len(references))
            return real(connection, references, version, check)

        try:
            with patch.object(library_validation, "validate_references", point_references):
                expected = fixture.repository.validate_startup()
            with patch.object(library_validation, "validate_references", counted):
                self.assertEqual(fixture.repository.validate_startup(), expected)
            self.assertEqual(queries, [64] * 8)
            with closing(fixture.repository.database._connect(readonly=False)) as connection:
                identity = fixture.ids[-1]
                generation = connection.execute("SELECT generation FROM collection").fetchone()[0]
                payload = json.dumps([generation, [[identity, 2]], None], separators=(",", ":"))
                connection.execute(
                    "UPDATE receipts SET result=? WHERE sequence=(SELECT max(sequence) FROM receipts)",
                    (payload,),
                )
            for implementation in (point_references, real):
                with (
                    patch.object(library_validation, "validate_references", implementation),
                    self.assertRaises(LibraryStorageError),
                ):
                    fixture.repository.validate_startup()
        finally:
            fixture.close()

    def test_missing_stale_precedence_and_deadline_keep_original_failure(self):
        with closing(sqlite3.connect(":memory:")) as connection:
            for table in (
                "categories",
                "items",
                "markers",
                "rotations",
                "rotation_categories",
                "catalog_overlays",
            ):
                connection.execute(f"CREATE TABLE {table}(id TEXT PRIMARY KEY,revision INTEGER)")
            connection.execute("INSERT INTO categories VALUES('one',5)")
            connection.execute("INSERT INTO items VALUES('one',9)")
            for references in ([("one", 6)], [("missing", 1)]):
                for implementation in (point_references, validate_references):
                    with self.assertRaises(LibraryStorageError):
                        implementation(connection, references, 7, lambda: None)
            validate_references(connection, [("one", 5)], 7, lambda: None)
            expected = LibraryStorageError("library_validation_incomplete")

            def expired():
                raise expected

            with self.assertRaises(LibraryStorageError) as caught:
                validate_references(connection, [("one", 5)], 7, expired)
            self.assertIs(caught.exception, expected)
            self.assertEqual(connection.execute("SELECT count(*) FROM categories").fetchone()[0], 1)
