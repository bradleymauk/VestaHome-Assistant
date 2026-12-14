"""Saved edits and metadata-only projections on disposable schema-17 Libraries."""

import sqlite3
import unittest
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import ConnectedLibraryFixture


class InstalledSavedEditTests(ConnectedLibraryFixture, unittest.TestCase):
    def create_repository(self, path, _text):
        self.path = path.parent / "content" / path.name
        return self.reopen()

    def reopen(self):
        installation = InstallationRepository(self.path)
        installation.validate_startup()
        return installation.repository

    def change_request(self, product, command, arguments):
        return dict(command=command, generation=self.generation(), arguments=arguments, **product)

    def reserve(self, product, command, **arguments):
        request = self.change_request(product, command, arguments)
        prepared = self.request("alice", "prepare", **request)
        return dict(**request, token=prepared["token"], confirmed=prepared["confirmation_required"])

    def change(self, product, command, **arguments):
        return self.request("alice", "execute", **self.reserve(product, command, **arguments))

    def create_board(self, product, name, category=SAVED_CATEGORY_ID):
        frame = (NoteMessage if product else LogicalMessage).blank().to_data()
        result = self.change(product, "create", name=name, category_id=category, message=frame)
        return self.read_board(product, result["references"][0][0])

    def read_board(self, product, identity):
        return self.request("alice", "get", **product, identity=identity)

    def read_page(self, product, **options):
        scope = product or {"presentation": True, "users_only": True}
        return self.request("alice", "items", **scope, **options)

    @contextmanager
    def metadata_only(self):
        connect = self.repository.database._connect
        statements = []

        def guarded(*, readonly):
            connection = connect(readonly=readonly)
            connection.set_trace_callback(statements.append)
            return connection

        with (
            patch.object(self.repository.database, "_connect", side_effect=guarded),
            patch.object(
                LibraryRecords, "_item_fields", side_effect=AssertionError("Board frame read")
            ),
        ):
            yield
        # The product-scoped TEMP view declares all item columns. The data
        # statements should neither select the item payload nor update it.
        for statement in statements:
            if " FROM items " in statement or statement.startswith("UPDATE main.items SET"):
                self.assertNotIn("payload", statement.lower())

    def test_saved_edit_commits_once_and_original_survives_restart(self):
        for product in ({}, {"product": "Note"}):
            with self.subTest(product=product):
                category = self.execute(
                    "admin", "add_category", {"name": f"Destination {bool(product)}"}
                )
                destination = category["references"][0][0]
                old = self.create_board(product, "Before")
                request = self.reserve(
                    product,
                    "edit",
                    **self.item_arguments(old),
                    category_id=destination,
                    name=" After ",
                )
                captured = datetime(2026, 10, 19, 13, 45, tzinfo=UTC)
                with (
                    self.metadata_only(),
                    patch.object(self.repository, "now", return_value=captured),
                    patch.object(
                        self.repository, "_after_commit", side_effect=OSError("lost reply")
                    ),
                    self.assertRaises(LibraryStorageError),
                ):
                    self.request("alice", "execute", **request, delta=1)
                self.repository = self.reopen()
                before = self.path.read_bytes()
                receipt = self.request("alice", "reconcile", **product, token=request["token"])
                self.assertEqual(receipt, self.request("alice", "execute", **request))
                self.assertEqual(self.path.read_bytes(), before)
                self.assertEqual(receipt["generation"], str(int(request["generation"]) + 1))
                after = self.read_board(product, old["id"])
                self.assertEqual(receipt["references"], [[old["id"], after["revision"]]])
                self.assertEqual(after["revision"], str(int(old["revision"]) + 1))
                self.assertEqual((after["name"], after["category_id"]), ("After", destination))
                self.assertEqual(after["captured_utc"], "2026-10-19T13:45:00Z")
                self.assertEqual(after["message"], old["message"])
                self.assertEqual(after["ownership"], old["ownership"])
                renamed = self.change(
                    product, "rename", **self.item_arguments(after), name="Renamed"
                )
                self.change(
                    product,
                    "move",
                    identity=old["id"],
                    revision=renamed["references"][0][1],
                    category_id=SAVED_CATEGORY_ID,
                )
                self.assertEqual(
                    self.read_board(product, old["id"])["captured_utc"], after["captured_utc"]
                )

    def test_board_tag_filter_and_lost_reply_use_authoritative_rows(self):
        for product in ({}, {"product": "Note"}):
            with self.subTest(product=product):
                board = self.create_board(product, "Tagged")
                request = self.reserve(
                    product, "set_tags", **self.item_arguments(board), tags=["Work", "Straße"]
                )
                with (
                    patch.object(
                        self.repository, "_after_commit", side_effect=OSError("lost reply")
                    ),
                    self.assertRaises(LibraryStorageError),
                ):
                    self.request("alice", "execute", **request)
                self.repository = self.reopen()
                before = self.path.read_bytes()
                receipt = self.request("alice", "reconcile", **product, token=request["token"])
                self.assertEqual(receipt, self.request("alice", "execute", **request))
                self.assertEqual(self.path.read_bytes(), before)
                exact = self.read_board(product, board["id"])
                self.assertEqual(exact["tags"], ["Straße", "Work"])
                self.assertEqual(receipt["references"], [[board["id"], exact["revision"]]])
                page = self.read_page(product, include_details=True)
                listed = next(entry for entry in page["entries"] if entry["id"] == board["id"])
                self.assertEqual(listed["revision"], exact["revision"])
                if not product:
                    filtered = self.request(
                        "alice",
                        "metadata_items",
                        collection=self.request("alice", "policy")["collection"],
                        trashed=False,
                        limit=32,
                        cursor=None,
                        tags=["WORK"],
                        match_all=True,
                    )
                    self.assertEqual([entry["id"] for entry in filtered["items"]], [board["id"]])

    def test_stale_duplicate_bad_category_and_bad_clock_preserve_exact_row(self):
        for product in ({}, {"product": "Note"}):
            with self.subTest(product=product):
                old = self.create_board(product, "Before rejected edit")
                self.create_board(product, "Taken")
                args = dict(**self.item_arguments(old), name="After", category_id=SAVED_CATEGORY_ID)
                before = self.path.read_bytes()
                with self.assertRaisesRegex(LibraryError, "stale_revision"):
                    self.reserve(product, "edit", **(args | {"revision": "999"}))
                self.assertEqual(self.path.read_bytes(), before)
                for changed, code in (
                    ({"name": "Taken"}, "duplicate_name"),
                    ({"category_id": str(uuid4())}, "category_missing"),
                    ({"name": "Color Field"}, "protected_name"),
                    ({}, "invalid_clock"),
                ):
                    with self.subTest(code=code):
                        request = self.reserve(product, "edit", **(args | changed))
                        before = self.path.read_bytes()
                        now = datetime(
                            2026, 1, 1, 9, tzinfo=None if code == "invalid_clock" else UTC
                        )
                        with (
                            patch.object(self.repository, "now", return_value=now),
                            self.assertRaisesRegex(LibraryError, code),
                        ):
                            self.request("alice", "execute", **request)
                        self.assertEqual(self.path.read_bytes(), before)
                        self.assertIsNone(
                            self.request("alice", "reconcile", **product, token=request["token"])
                        )
                        self.assertEqual(self.read_board(product, old["id"]), old)

    def test_saved_and_archived_details_read_metadata_only_and_fail_closed_on_corruption(self):
        for product in ({}, {"product": "Note"}):
            with self.subTest(product=product):
                category, revision = self.execute(
                    "admin", "add_category", {"name": f"Original {bool(product)}"}
                )["references"][0]
                archived = self.create_board(product, "Archived", category)
                self.change(product, "delete", **self.item_arguments(archived))
                self.execute(
                    "admin",
                    "rename_category",
                    dict(identity=category, revision=revision, name=f"New {bool(product)}"),
                )
                ids = [self.create_board(product, f"Item {i}")["id"] for i in range(3)]
                before = self.path.read_bytes()
                with self.metadata_only():
                    saved = self.read_page(product, limit=2, include_details=True)
                    tail = self.read_page(
                        product, cursor=saved["next_cursor"], limit=2, include_details=True
                    )
                    deleted = self.read_page(product, trashed=True, include_details=True)
                    rows = saved["entries"] + tail["entries"]
                    self.assertCountEqual([row["id"] for row in rows], ids)
                    self.assertTrue(
                        all(
                            row["category_name"] == "Saved" and "message" not in row for row in rows
                        )
                    )
                    self.assertEqual(
                        deleted["entries"][0]["category_name"], f"Original {bool(product)}"
                    )
                    self.assertNotIn("message", deleted["entries"][0])
                    for invalid in (None, 0, 1, "true", []):
                        with self.assertRaises(LibraryError):
                            self.read_page(product, include_details=invalid)
                self.assertEqual(self.path.read_bytes(), before)
                with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
                    timestamp = connection.execute(
                        "SELECT captured_utc FROM items WHERE id=?", (ids[0],)
                    ).fetchone()[0]
                    try:
                        connection.execute(
                            "UPDATE items SET captured_utc='2026-02-30T00:00:00Z' WHERE id=?",
                            (ids[0],),
                        )
                        corrupt = self.path.read_bytes()
                        with self.assertRaises(LibraryStorageError):
                            self.read_page(product, include_details=True)
                        self.assertEqual(self.path.read_bytes(), corrupt)
                    finally:
                        connection.execute(
                            "UPDATE items SET captured_utc=? WHERE id=?", (timestamp, ids[0])
                        )
