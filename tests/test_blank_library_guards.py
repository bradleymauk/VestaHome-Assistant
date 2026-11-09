"""Write-only blank protection over retained data and disposable SQLite stores."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError, MemoryLibrary
from custom_components.vestahome.domain.library_names import (
    comparison_key,
    normalize_name,
    saved_board_name,
)
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.gateway_library_adoption import _check_creations
from custom_components.vestahome.library_database import LibraryDatabase
from custom_components.vestahome.library_records import LibraryRecords
from custom_components.vestahome.library_repository import SqliteLibrary
from tests import test_owned_merge as owned_merge_fixture
from tests.test_catalog_storage import CatalogStorageFixture
from tests.test_connected_library import ConnectedLibraryFixture


class BlankNameTests(unittest.TestCase):
    def test_read_normalization_stays_lossless_and_write_name_is_reserved(self):
        for name in ("blank", " BLANK ", "\tBlank\u00a0"):
            with self.subTest(name=name):
                self.assertEqual(comparison_key(normalize_name(name)), "BLANK")
                with self.assertRaisesRegex(LibraryError, "^protected_name$"):
                    saved_board_name(name)
        self.assertEqual(saved_board_name("blank board"), "blank board")
        self.assertEqual(saved_board_name("b lank"), "b lank")

    def test_memory_retained_conflict_can_be_read_and_renamed_away(self):
        library = MemoryLibrary()
        original = library.create("Before", SAVED_CATEGORY_ID, LogicalMessage.blank())
        retained = replace(original, name="bLaNk")
        library._items[retained.id] = retained
        generation = library.generation
        self.assertEqual(library.find_name(" blank "), (retained,))
        with self.assertRaisesRegex(LibraryError, "^protected_name$"):
            library.overwrite(retained.id, retained.revision, LogicalMessage.blank())
        self.assertEqual(library.generation, generation)
        self.assertEqual(library.get(retained.id), retained)
        renamed = library.rename(retained.id, retained.revision, "Recovered explicitly")
        self.assertEqual(renamed.name, "Recovered explicitly")

    def test_memory_create_and_allocator_cannot_create_virtual_blank(self):
        library = MemoryLibrary()
        for name in ("blank", " BLANK "):
            with self.assertRaisesRegex(LibraryError, "^protected_name$"):
                library.create(name, SAVED_CATEGORY_ID, LogicalMessage.blank())
        collision = MemoryLibrary(new_id=lambda: BLANK_SOURCE_ID)
        with self.assertRaisesRegex(LibraryError, "^protected_name$"):
            collision.create("Ordinary", SAVED_CATEGORY_ID, LogicalMessage.blank())
        self.assertEqual(collision.items(), ())
        self.assertEqual(collision.generation, 0)
        self.assertEqual(library.add_category("blank").name, "blank")


class BlankSqlTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "library.sqlite3"
        LibraryDatabase(self.path).create()
        self.store = SqliteLibrary(self.path)
        self.message = LogicalMessage.blank()

    def rows(self):
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            return tuple(
                tuple(connection.execute("SELECT * FROM " + table + " ORDER BY 1"))
                for table in ("collection", "items", "categories", "markers")
            )

    def retain_conflict(self):
        item = self.store.create("Before", SAVED_CATEGORY_ID, self.message)
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute(
                "UPDATE items SET name=?,name_key=? WHERE id=?",
                ("Blank", comparison_key("Blank").encode(), item.id),
            )
        return self.store.get(item.id)

    def test_sql_create_rename_and_overwrite_reject_without_changing_any_row(self):
        item = self.store.create("Ordinary", SAVED_CATEGORY_ID, self.message)
        for name in ("blank", " BLANK ", "\tBlank\u00a0"):
            before = self.rows()
            with self.subTest(name=name):
                with self.assertRaisesRegex(LibraryError, "^protected_name$"):
                    self.store.create(name, SAVED_CATEGORY_ID, self.message)
                with self.assertRaisesRegex(LibraryError, "^protected_name$"):
                    self.store.rename(item.id, item.revision, name)
            self.assertEqual(before, self.rows())

    def test_retained_name_does_not_corrupt_readers_or_silently_restore_with_a_suffix(self):
        retained = self.retain_conflict()
        self.store.validate_startup()
        self.assertEqual(self.store.find_name(" blank "), retained)
        before = self.rows()
        with self.assertRaisesRegex(LibraryError, "^protected_name$"):
            self.store.overwrite(retained.id, retained.revision, self.message)
        self.assertEqual(before, self.rows())
        deleted = self.store.delete(retained.id, retained.revision)
        before = self.rows()
        with self.assertRaisesRegex(LibraryError, "^protected_name$"):
            self.store.restore(deleted.id, deleted.revision)
        self.assertEqual(before, self.rows())
        self.assertEqual(self.store.get(deleted.id).name, "Blank")

    def test_retained_active_conflict_renames_away_under_ordinary_revision_checks(self):
        retained = self.retain_conflict()
        renamed = self.store.rename(retained.id, retained.revision, "Recovered explicitly")
        self.assertEqual(renamed.name, "Recovered explicitly")
        self.store.validate_startup()

    def test_blank_uuid_is_denied_for_all_ordinary_mutations_and_direct_record_writes(self):
        item = self.store.create("Ordinary", SAVED_CATEGORY_ID, self.message)
        identity = str(BLANK_SOURCE_ID)
        before = self.rows()
        for operation in (
            lambda: self.store.rename(identity, 1, "Another"),
            lambda: self.store.overwrite(identity, 1, self.message),
            lambda: self.store.delete(identity, 1),
            lambda: self.store.restore(identity, 1),
            lambda: self.store.purge(identity, 1),
        ):
            with self.assertRaisesRegex(LibraryError, "^protected_name$"):
                operation()
            self.assertEqual(before, self.rows())
        with closing(LibraryDatabase(self.path)._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            records = LibraryRecords(connection, self.store.generation)
            with self.assertRaisesRegex(LibraryError, "^protected_name$"):
                records.write_item(replace(item, id=identity))
            with self.assertRaisesRegex(LibraryError, "^protected_name$"):
                ConnectedRecords(connection, records.generation).set_privacy(identity, 1, True)
            connection.execute("ROLLBACK")
        self.assertEqual(before, self.rows())

    def test_retained_uuid_conflict_cannot_be_changed_by_bulk_category_or_order_writes(self):
        category = self.store.add_category("Bucket")
        item = self.store.create("Ordinary", category.id, self.message)
        identity = str(BLANK_SOURCE_ID)
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("UPDATE items SET id=? WHERE id=?", (identity, item.id))
        before = self.rows()
        self.assertEqual(self.store.get(identity).name, "Ordinary")
        with self.assertRaisesRegex(LibraryError, "^protected_name$"):
            self.store.reorder_items(category.id, [identity], self.store.generation)
        with self.assertRaisesRegex(LibraryError, "^protected_name$"):
            self.store.delete_category(
                category.id, category.revision, self.store.generation, disposition="delete"
            )
        self.assertEqual(before, self.rows())


class BlankAdoptionTests(CatalogStorageFixture, unittest.TestCase):
    def test_adoption_rejects_reserved_board_names_and_uuid_before_any_creation(self):
        path = self.fresh()
        for name, identity in ((" BLANK ", str(uuid4())), ("Ordinary", str(BLANK_SOURCE_ID))):
            proposal = {"categories": [], "boards": [{"id": identity, "name": name}]}
            with self.subTest(name=name), self.assertRaisesRegex(LibraryError, "^protected_name$"):
                self.transact(
                    path, lambda catalog, proposal=proposal: _check_creations(catalog, proposal)
                )
            self.inspect(path)


class BlankOwnedMergeTests(ConnectedLibraryFixture, unittest.TestCase):
    payload = owned_merge_fixture.OwnedMergeTests.payload
    call = owned_merge_fixture.OwnedMergeTests.call

    def test_owned_active_and_deleted_imports_do_not_rename_reserved_names(self):
        for deleted in (False, True):
            payload = self.payload(name=" BLANK ", deleted=deleted)
            if deleted:
                payload["entry"]["deleted_utc"] = "2026-10-02T12:00:00Z"
            with (
                self.subTest(deleted=deleted),
                self.assertRaisesRegex(LibraryError, "^protected_name$"),
            ):
                self.call(payload)
        self.assertEqual(self.request("alice", "items", users_only=True)["entries"], [])

    def test_forged_ordinary_import_cannot_claim_rotation_blank_source_id(self):
        payload = self.payload(identity=str(BLANK_SOURCE_ID))
        with self.assertRaisesRegex(LibraryError, "^protected_name$"):
            self.call(payload)
        # A normal import remains an ordinary saved row, never a virtual source.
        normal = self.call(self.payload())
        self.assertNotEqual(normal["canonical"], str(BLANK_SOURCE_ID))

    def test_connected_create_and_rename_share_the_write_only_reserved_name_rule(self):
        for name in ("blank", " BLANK "):
            with self.assertRaisesRegex(LibraryError, "^protected_name$"):
                self.create(name=name)
        item = self.create(name="Ordinary")
        with self.assertRaisesRegex(LibraryError, "^protected_name$"):
            self.execute("alice", "rename", self.item_arguments(item) | {"name": "Blank"})
        self.assertEqual(self.request("alice", "get", identity=item["id"])["name"], "Ordinary")

    def test_connected_forged_blank_privacy_and_item_edits_are_denied(self):
        for command, extra in (("set_privacy", {"private": True}), ("rename", {"name": "X"})):
            with (
                self.subTest(command=command),
                self.assertRaisesRegex(LibraryError, "^protected_name$"),
            ):
                self.execute(
                    "admin", command, {"identity": str(BLANK_SOURCE_ID), "revision": "1"} | extra
                )
