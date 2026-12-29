"""Catalog transaction faults with the installed schema and disposable data."""

import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from custom_components.vestahome import rotation_storage
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.connected_library_schema import (
    OPERATION_PRODUCT_VERSION,
    initialize,
)
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_mutations import LibraryMutations
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_catalog_records import CatalogRecords
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import (
    LibraryDatabase,
    LibraryMetadata,
    LibraryStorageError,
    _reserve,
)
from custom_components.vestahome.library_records import LibraryRecords

ROOT = Path(__file__).resolve().parents[1]
CANDLE = "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"


class CatalogStorageFixture:
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="vestahome-catalog-probe-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.text = (ROOT / "contracts/spec/graphic-catalog-v1.json").read_text(encoding="utf-8")
        self.index = 0
        self.owners = {}

    def fresh(self):
        self.index += 1
        path = self.root / f"catalog{self.index}.sqlite3"
        owner = ConnectedLibraryRepository(path, self.text)
        owner.create_fresh()
        owner.validate_startup()
        self.owners[path] = owner
        return path

    def transact(self, path, operation, *, write=True):
        def run(catalog):
            result = operation(catalog)
            if write and catalog.records.changed:
                # These fault fixtures enter beneath role admission. Treat new
                # synthetic rows as controller-owned before validating on reopen.
                catalog.connection.execute(
                    "INSERT INTO item_ownership "
                    "SELECT i.id,NULL,NULL,0,i.id FROM items i "
                    "LEFT JOIN item_ownership o ON o.id=i.id WHERE o.id IS NULL"
                )
            return result

        return CatalogRepository._transaction(self.owners[path], run, write=write)

    def inspect(self, path, text=None):
        owner = ConnectedLibraryRepository(path, self.text if text is None else text)
        return owner.validate_startup()

    def corrupt(self, path, sql, values=()):
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(sql, values)


class CatalogStorageTests(CatalogStorageFixture, unittest.TestCase):
    def test_each_catalog_operation_reads_fresh_metadata_once_and_rejects_later_drift(self):
        path = self.fresh()

        def check(catalog):
            self.assertIs(type(catalog.metadata), LibraryMetadata)
            self.assertIs(catalog.connection, catalog.records.connection)
            self.assertEqual(catalog.metadata.generation, catalog.records.generation)
            self.assertTrue(catalog.connection.in_transaction)
            return catalog.metadata

        with patch.object(LibraryDatabase, "_metadata", wraps=LibraryDatabase._metadata) as read:
            first = self.transact(path, check, write=False)
            self.assertEqual(read.call_count, 1)
            second = self.transact(path, check)
            self.assertEqual(read.call_count, 2)
            self.assertEqual(first, second)
            self.assertIsNot(first, second)
            self.corrupt(
                path, "UPDATE categories SET name='Invalid' WHERE id=?", (SAVED_CATEGORY_ID,)
            )
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                self.transact(path, check, write=False)
            self.assertEqual(read.call_count, 3)

    def test_catalog_rejects_foreign_connection_and_rechecks_existing_records(self):
        path = self.fresh()
        database = LibraryDatabase(path)
        with (
            closing(database._connect(readonly=False)) as connection,
            closing(database._connect(readonly=True)) as other,
        ):
            connection.execute("BEGIN IMMEDIATE")
            other.execute("BEGIN")
            foreign = LibraryRecords(other, 0)
            with self.assertRaisesRegex(LibraryStorageError, "catalog_transaction_required"):
                CatalogRecords(connection, self.text, records_factory=lambda *_: foreign)
            records = LibraryRecords(connection, 0)
            catalog = CatalogRecords.from_records(records, self.text)
            self.assertIs(catalog.records, records)
            connection.execute("UPDATE collection SET generation=generation+1")
            with self.assertRaisesRegex(LibraryError, "stale_generation"):
                CatalogRecords.from_records(records, self.text)
            with self.assertRaisesRegex(LibraryError, "stale_generation"):
                catalog.guard()
            connection.execute("ROLLBACK")

    def test_attached_execution_rechecks_after_registration_before_dispatch(self):
        path = self.fresh()
        owner = self.owners[path]
        admit = rotation_storage.admit_history

        def change_generation(connection, *args, **kwargs):
            admit(connection, *args, **kwargs)
            connection.execute("UPDATE collection SET generation=generation+1")

        with (
            patch.object(rotation_storage, "admit_history", change_generation),
            self.assertRaisesRegex(LibraryError, "stale_generation"),
        ):
            CatalogRepository._transaction(
                owner, lambda _: self.fail("dispatched stale catalog"), write=True, rotation=True
            )
        self.assertEqual(self.inspect(path).generation, 0)

        # A different valid Library can carry the same generation. Neither an
        # ordinary writer nor an attached writer may claim it for this owner.
        path.write_bytes(self.fresh().read_bytes())
        before = path.read_bytes()
        for rotation in (False, True):
            with (
                self.subTest(rotation=rotation),
                patch.object(rotation_storage, "admit_history") as registration,
                self.assertRaisesRegex(LibraryError, "connected_library_changed"),
            ):
                CatalogRepository._transaction(
                    owner,
                    lambda _: self.fail("dispatched foreign catalog"),
                    write=True,
                    rotation=rotation,
                )
            registration.assert_not_called()
            self.assertEqual(path.read_bytes(), before)

    def test_retired_header_and_missing_rotation_recent_index_fail_closed(self):
        for defect, expected in (
            ("PRAGMA user_version=17", "unsupported_library_schema"),
            ("DROP INDEX rotation_category_recent", "invalid_library_store"),
        ):
            with self.subTest(defect=defect):
                path = self.fresh()
                self.corrupt(path, defect)
                before = path.read_bytes()
                with self.assertRaisesRegex(LibraryStorageError, expected):
                    self.inspect(path)
                self.assertEqual(path.read_bytes(), before)

    def test_fresh_registry_and_overlays_reopen_without_stored_original_payloads(self):
        path = self.fresh()
        self.assertEqual(self.inspect(path).generation, 0)
        before = path.read_bytes()
        with closing(LibraryDatabase(path)._connect(readonly=True)) as connection:
            self.assertEqual(
                connection.execute("PRAGMA user_version").fetchone(), (OPERATION_PRODUCT_VERSION,)
            )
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

    def test_catalog_seed_refuses_an_existing_catalog_without_writing(self):
        path = self.fresh()
        before = path.read_bytes()
        with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(LibraryStorageError, "requires_fresh"):
                initialize(connection, self.text, str(UUID(int=1000)))
            connection.execute("ROLLBACK")
        self.assertEqual(path.read_bytes(), before)

    def test_initialization_rollback_preserves_reserved_file_without_partial_schema(self):
        path = self.root / "interrupted.sqlite3"
        _reserve(path)
        with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            initialize(connection, self.text, str(UUID(int=1000)))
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
                initialize(None, self.text, str(UUID(int=1000)))
        path = self.fresh()
        before = path.read_bytes()
        with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
            with self.assertRaisesRegex(LibraryStorageError, "catalog_transaction_required"):
                CatalogRecords.from_records(LibraryRecords(connection, 0), self.text)
            connection.execute("BEGIN")
            catalog = CatalogRecords.from_records(LibraryRecords(connection, 0), self.text)
            with patch("asyncio.get_running_loop", return_value=object()):
                with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                    catalog.get(CANDLE)
            connection.execute("ROLLBACK")
            with self.assertRaisesRegex(LibraryStorageError, "catalog_transaction_required"):
                catalog.get(CANDLE)
        self.assertEqual(path.read_bytes(), before)
