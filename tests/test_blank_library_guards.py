"""Write-only blank protection over retained data and disposable SQLite stores."""

import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace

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
from tests import test_owned_merge as owned_merge_fixture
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


class BlankSqlTests(ConnectedLibraryFixture, unittest.TestCase):
    def retained(self):
        item = self.create(name="Before")
        path = self.repository.database._path
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(
                "UPDATE items SET name=?,name_key=? WHERE id=?",
                ("Blank", comparison_key("Blank").encode(), item["id"]),
            )
        self.repository.validate_startup()
        return self.request("alice", "get", identity=item["id"])

    def test_retained_name_stays_readable_but_cannot_be_overwritten_or_restored(self):
        retained = self.retained()
        self.assertEqual(retained["name"], "Blank")
        with self.assertRaisesRegex(LibraryError, "protected_name"):
            self.execute(
                "alice", "overwrite", self.item_arguments(retained) | {"message": self.message}
            )
        deleted = self.execute("alice", "delete", self.item_arguments(retained))
        with self.assertRaisesRegex(LibraryError, "protected_name"):
            self.execute(
                "alice",
                "restore",
                dict(identity=retained["id"], revision=deleted["references"][0][1]),
            )
        self.assertEqual(self.request("alice", "get", identity=retained["id"])["name"], "Blank")
        self.assertTrue(self.request("alice", "get", identity=retained["id"])["trashed"])

    def test_retained_active_conflict_renames_away_under_ordinary_revision_checks(self):
        retained = self.retained()
        self.execute(
            "alice", "rename", self.item_arguments(retained) | {"name": "Recovered explicitly"}
        )
        self.repository.validate_startup()
        self.assertEqual(
            self.request("alice", "get", identity=retained["id"])["name"], "Recovered explicitly"
        )

    def test_blank_uuid_is_denied_for_ordinary_mutations_and_direct_record_writes(self):
        identity = str(BLANK_SOURCE_ID)
        for command, extra in (
            ("overwrite", {"message": self.message}),
            ("delete", {}),
            ("restore", {}),
            ("purge", {}),
        ):
            with (
                self.subTest(command=command),
                self.assertRaisesRegex(LibraryError, "protected_name"),
            ):
                self.prepare("admin", command, dict(identity=identity, revision="1", **extra))
        item = self.create()
        before = self.repository.database._path.read_bytes()
        with closing(self.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            records = ConnectedRecords(connection, int(self.generation()))
            with self.assertRaisesRegex(LibraryError, "protected_name"):
                records.write_item(replace(records.item(item["id"]), id=identity))
            with self.assertRaisesRegex(LibraryError, "protected_name"):
                records.set_privacy(identity, 1, True)
            connection.execute("ROLLBACK")
        self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_retained_uuid_conflict_blocks_bulk_category_retirement(self):
        category, revision = self.execute("admin", "add_category", {"name": "Bucket"})[
            "references"
        ][0]
        item = self.create()
        self.execute("alice", "move", self.item_arguments(item) | {"category_id": category})
        path = self.repository.database._path
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(
                "UPDATE items SET id=? WHERE id=?", (str(BLANK_SOURCE_ID), item["id"])
            )
        generation = self.generation()
        before = path.read_bytes()
        for command, fields in (
            ("reorder_items", dict(category_id=category, identities=[str(BLANK_SOURCE_ID)])),
            ("delete_category", dict(identity=category, revision=revision, disposition="delete")),
        ):
            with (
                self.subTest(command=command),
                self.assertRaisesRegex(LibraryError, "protected_name"),
            ):
                self.prepare("admin", command, dict(fields, generation=generation))
        self.assertEqual(path.read_bytes(), before)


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
