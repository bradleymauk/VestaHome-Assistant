"""Unchanged native receipts use real disposable SQL without taking a write lock."""

import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from custom_components.vestahome import attribution_store
from custom_components.vestahome.library_database import LibraryStorageError
from tests.attribution_fixture import leave_one_attribution_slot


class AttributionReplayTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-attribution-replay-")
        self.addCleanup(temporary.cleanup)
        self.store = attribution_store.AttributionStore(Path(temporary.name) / "actors.sqlite3")
        self.record = ("create_board", "synthetic-board:receipt", "original-user")
        self.store.record("native_boards", (self.record,))

    def test_empty_projection_does_not_create_a_store(self):
        store = attribution_store.AttributionStore(self.store.path.with_name("empty.sqlite3"))
        store.record("native_boards", ())
        self.assertFalse(store.path.exists())
        self.assertFalse(store.marker.exists())

    def test_known_receipt_needs_no_write_lock_and_cannot_replace_original_actor(self):
        before = self.store.path.read_bytes()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            try:
                self.store.record("native_boards", (self.record,))
                self.store.record(
                    "native_boards", ((self.record[0], self.record[1], "other-user"),)
                )
            finally:
                writer.execute("ROLLBACK")
        self.assertEqual(before, self.store.path.read_bytes())
        self.assertEqual(self.store.resolve("native_boards", *self.record[:2]), "original-user")

    def test_missing_receipt_keeps_write_fence_and_atomic_mixed_group(self):
        missing = ("edit_board", "synthetic-new:receipt", "new-user")
        before = self.store.snapshot()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            try:
                with (
                    patch.object(attribution_store, "LOCK_TIMEOUT_SECONDS", 0.02),
                    self.assertRaises(LibraryStorageError),
                ):
                    self.store.record("native_boards", (self.record, missing))
            finally:
                writer.execute("ROLLBACK")
        self.assertEqual(before, self.store.snapshot())
        self.store.record("native_boards", (self.record, missing))
        self.assertEqual(self.store.resolve("native_boards", *missing[:2]), "new-user")
        self.assertEqual(self.store.resolve("native_boards", *self.record[:2]), "original-user")

    def test_read_proof_rejects_corrupt_stored_actor(self):
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("UPDATE actions SET actor=?", ("invalid actor",))
        before = self.store.path.read_bytes()
        with self.assertRaises(LibraryStorageError):
            self.store.record("native_boards", (self.record,))
        self.assertEqual(before, self.store.path.read_bytes())

    def test_unchanged_proof_still_validates_supplied_scope_and_actor(self):
        for scope, record in (
            ("", self.record),
            ("native_boards", (*self.record[:2], "bad actor")),
        ):
            with self.subTest(scope=scope), self.assertRaises(LibraryStorageError):
                self.store.record(scope, (record,))

    def test_production_capacity_accepts_twenty_thousand_and_refuses_next_stamp(self):
        leave_one_attribution_slot(self.store)
        final = ("create", "last-stamp", "synthetic-actor")
        self.store.record("synthetic-library", (final,))
        self.assertEqual(len(self.store.snapshot()), 20_000)
        with self.assertRaisesRegex(LibraryStorageError, "attribution_capacity"):
            self.store.record("synthetic-library", (("create", "over-limit", "synthetic-actor"),))
        self.assertEqual(self.store.resolve("synthetic-library", *final[:2]), final[2])
        self.assertIsNone(self.store.resolve("synthetic-library", "create", "over-limit"))
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("INSERT INTO actions VALUES('outside','create','excess','actor')")
        with self.assertRaisesRegex(LibraryStorageError, "attribution_unavailable"):
            self.store.snapshot()
