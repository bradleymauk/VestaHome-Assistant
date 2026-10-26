"""Opt-in catalog SQL foundation in temporary files; never runtime/HA migration."""

import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_mutations import LibraryMutations
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_catalog_records import CatalogRecords
from custom_components.vestahome.library_catalog_schema import initialize_catalog_candidate
from custom_components.vestahome.library_database import (
    LibraryDatabase,
    LibraryStorageError,
    _reserve,
)
from custom_components.vestahome.library_records import LibraryRecords
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_validation import validate

ROOT = Path(__file__).resolve().parents[1]
CANDLE = "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"


class CatalogStorageFixture:
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="vestahome-catalog-probe-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.text = (ROOT / "custom_components/vestahome/graphic-catalog-v1.json").read_text(
            encoding="utf-8"
        )
        self.index = 0

    def fresh(self):
        self.index += 1
        path = self.root / f"catalog{self.index}.sqlite3"
        _reserve(path)
        database = LibraryDatabase(path)
        with closing(database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                initialize_catalog_candidate(connection, self.text, str(UUID(int=1000)))
                validate(LibraryRecords(connection, 0), catalog_text=self.text)
                connection.execute("COMMIT")
            except BaseException:
                connection.execute("ROLLBACK")
                raise
        return path

    def transact(self, path, operation, *, write=True):
        with closing(LibraryDatabase(path)._connect(readonly=not write)) as connection:
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                metadata = LibraryDatabase._metadata(connection, expected_version=6)
                records = LibraryRecords(connection, metadata.generation)
                result = operation(CatalogRecords(records, self.text))
                if records.changed:
                    connection.execute("UPDATE collection SET generation=generation+1")
                connection.execute("COMMIT")
                return result
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise

    def inspect(self, path, text=None):
        with closing(LibraryDatabase(path)._connect(readonly=True)) as connection:
            connection.execute("BEGIN")
            metadata = LibraryDatabase._metadata(connection, expected_version=6)
            return validate(
                LibraryRecords(connection, metadata.generation),
                catalog_text=self.text if text is None else text,
            )

    def corrupt(self, path, sql, values=()):
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(sql, values)


class CatalogStorageTests(CatalogStorageFixture, unittest.TestCase):
    def test_fresh_registry_and_overlays_reopen_without_stored_original_payloads(self):
        path = self.fresh()
        self.assertEqual(self.inspect(path).generation, 0)
        before = path.read_bytes()
        with closing(LibraryDatabase(path)._connect(readonly=True)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (6,))
            self.assertEqual(
                connection.execute("SELECT count(*) FROM catalog_assets").fetchone(), (30,)
            )
            self.assertEqual(
                connection.execute("SELECT count(*) FROM catalog_overlays").fetchone(), (30,)
            )
            self.assertEqual(connection.execute("SELECT count(*) FROM categories").fetchone(), (8,))
            self.assertEqual(connection.execute("SELECT count(*) FROM items").fetchone(), (0,))
            for table in ("catalog_assets", "catalog_overlays", "catalog_state"):
                columns = [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
                self.assertNotIn("payload", columns)
        state = self.transact(path, lambda catalog: catalog.get(CANDLE), write=False)
        self.assertFalse(state.hidden)
        self.assertEqual(self.inspect(path).generation, 0)
        self.assertEqual(path.read_bytes(), before)

    def test_original_move_and_hide_commit_together_and_advance_generation_once(self):
        path = self.fresh()

        def change(catalog):
            state = catalog.get(CANDLE)
            state = catalog.move_original(CANDLE, state.revision, 0, SAVED_CATEGORY_ID)
            return catalog.hide_original(CANDLE, state.revision, 0)

        changed = self.transact(path, change)
        self.assertEqual(
            (changed.category_id, changed.hidden, changed.revision), (SAVED_CATEGORY_ID, True, 3)
        )
        reopened = self.transact(path, lambda catalog: catalog.get(CANDLE), write=False)
        self.assertEqual(reopened, changed)
        self.assertEqual(self.inspect(path).generation, 1)

    def test_overlay_failure_rolls_back_metadata_revision_and_generation(self):
        path = self.fresh()
        before = path.read_bytes()

        def fail(catalog):
            state = catalog.get(CANDLE)
            catalog.move_original(CANDLE, state.revision, 0, SAVED_CATEGORY_ID)
            raise RuntimeError("synthetic failure before COMMIT")

        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            self.transact(path, fail)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.inspect(path).generation, 0)

    def test_noops_and_stale_or_boolean_fences_preserve_every_byte(self):
        path = self.fresh()
        state = self.transact(path, lambda catalog: catalog.get(CANDLE), write=False)
        before = path.read_bytes()
        self.transact(
            path,
            lambda catalog: catalog.move_original(CANDLE, state.revision, 0, state.category_id),
        )
        self.assertEqual(path.read_bytes(), before)
        for revision, generation in (
            (True, 0),
            (state.revision + 1, 0),
            (state.revision, True),
            (state.revision, 1),
        ):
            with self.assertRaises(LibraryError):
                self.transact(
                    path,
                    lambda catalog, revision=revision, generation=generation: catalog.hide_original(
                        CANDLE, revision, generation
                    ),
                )
            self.assertEqual(path.read_bytes(), before)
        hidden = self.transact(
            path, lambda catalog: catalog.hide_original(CANDLE, state.revision, 0)
        )
        before = path.read_bytes()
        self.transact(path, lambda catalog: catalog.hide_original(CANDLE, hidden.revision, 1))
        self.assertEqual(path.read_bytes(), before)

    def test_existing_schema_four_and_default_runtime_are_not_upgraded_or_enabled(self):
        path = self.root / "existing.sqlite3"
        LibraryDatabase(path).create()
        store = SqliteLibrary(path)
        store.create("Preserved", SAVED_CATEGORY_ID, LogicalMessage.blank())
        before = path.read_bytes()
        with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(LibraryStorageError, "requires_fresh"):
                initialize_catalog_candidate(connection, self.text, str(UUID(int=1000)))
            connection.execute("ROLLBACK")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(len(store.page_items().entries), 1)
        candidate = self.fresh()
        before = candidate.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            LibraryDatabase(candidate).inspect()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            SqliteLibrary(candidate).validate_startup()
        self.assertEqual(candidate.read_bytes(), before)

    def test_initialization_rollback_preserves_reserved_file_without_partial_schema(self):
        path = self.root / "interrupted.sqlite3"
        _reserve(path)
        with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            initialize_catalog_candidate(connection, self.text, str(UUID(int=1000)))
            connection.execute("ROLLBACK")
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (0,))
            self.assertEqual(
                connection.execute("SELECT count(*) FROM sqlite_schema").fetchone(), (0,)
            )
        self.assertTrue(path.exists())

    def test_schema_registry_overlay_and_baseline_corruption_fail_read_only(self):
        statements = (
            "UPDATE catalog_state SET manifest_sha256=zeroblob(32)",
            "UPDATE catalog_state SET revision=2",
            "UPDATE catalog_assets SET name='Mutated' WHERE preset_key='BirthdayCandle'",
            "UPDATE catalog_overlays SET rank=31 WHERE id='" + CANDLE + "'",
            "DELETE FROM catalog_overlays WHERE id='" + CANDLE + "'",
            "INSERT INTO markers VALUES ('" + CANDLE + "',1)",
            "DROP INDEX catalog_category_order",
            "CREATE TABLE unknown (payload TEXT)",
        )
        for statement in statements:
            path = self.fresh()
            self.corrupt(path, statement)
            before = hashlib.sha256(path.read_bytes()).digest()
            with self.subTest(statement=statement), self.assertRaises(LibraryStorageError):
                self.inspect(path)
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)
        path = self.fresh()
        before = path.read_bytes()
        with self.assertRaises(LibraryStorageError):
            self.inspect(path, self.text + " ")
        self.assertEqual(path.read_bytes(), before)

    def test_reserved_user_name_requires_explicit_link_for_semantic_admission(self):
        path = self.fresh()

        def insert(catalog):
            commands = LibraryMutations(
                catalog.records,
                new_id=lambda: UUID(int=8),
                now=lambda: datetime(2026, 1, 1, tzinfo=UTC),
            )
            return commands.create("Candle", SAVED_CATEGORY_ID, LogicalMessage.blank())

        item = self.transact(path, insert)
        before = path.read_bytes()
        with self.assertRaises(LibraryStorageError):
            self.inspect(path)
        self.assertEqual(path.read_bytes(), before)
        self.corrupt(
            path,
            "UPDATE catalog_overlays SET hidden=1,replacement_id=? WHERE id=?",
            (item.id, CANDLE),
        )
        self.assertEqual(self.inspect(path).generation, 1)
        self.corrupt(
            path, "UPDATE items SET name='Other',name_key=? WHERE id=?", (b"OTHER", item.id)
        )
        with self.assertRaises(LibraryStorageError):
            self.inspect(path)

    def test_active_loop_or_absent_transaction_never_admits_candidate_work(self):
        with patch("asyncio.get_running_loop", return_value=object()):
            with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                initialize_catalog_candidate(None, self.text, str(UUID(int=1000)))
        path = self.fresh()
        before = path.read_bytes()
        with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
            with self.assertRaisesRegex(LibraryStorageError, "catalog_transaction_required"):
                CatalogRecords(LibraryRecords(connection, 0), self.text)
            connection.execute("BEGIN")
            catalog = CatalogRecords(LibraryRecords(connection, 0), self.text)
            with patch("asyncio.get_running_loop", return_value=object()):
                with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                    catalog.get(CANDLE)
            connection.execute("ROLLBACK")
            with self.assertRaisesRegex(LibraryStorageError, "catalog_transaction_required"):
                catalog.get(CANDLE)
        self.assertEqual(path.read_bytes(), before)
