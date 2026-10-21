"""Stateless bidirectional metadata reads in owned synthetic databases only."""

import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

from test_catalog_storage import CatalogStorageFixture

from custom_components.vestahome import library_catalog_wire, library_wire
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import LibraryDatabase
from custom_components.vestahome.library_repository import SqliteLibrary


class ReversePageTests(CatalogStorageFixture, unittest.TestCase):
    def stores(self):
        catalog = CatalogRepository(self.fresh(), self.text)
        catalog.validate_startup()
        path = self.root / "legacy.sqlite3"
        LibraryDatabase(path).create()
        legacy = SqliteLibrary(path)
        for index in range(35):
            for store in (catalog, legacy):
                args = (f"Synthetic {index}", SAVED_CATEGORY_ID, LogicalMessage.blank())
                token = store.prepare("create", *args)
                store.execute(token, "create", *args)
        return legacy, catalog

    def test_forward_reverse_round_trip_keeps_order_and_bounded_metadata_without_payload_reads(
        self,
    ):
        for index, store in enumerate(self.stores()):
            for options in ({}, {"users_only": True}) if index else ({},):
                with (
                    self.subTest(catalog=bool(index), options=options),
                    patch(
                        "custom_components.vestahome.library_records.LibraryRecords.item",
                        side_effect=AssertionError("No board payload reads"),
                    ),
                ):
                    pages = [store.page_items(limit=7, **options)]
                    self.assertIsNone(pages[0].previous_cursor)
                    while pages[-1].next_cursor:
                        pages.append(
                            store.page_items(limit=7, cursor=pages[-1].next_cursor, **options)
                        )
                    expected = [entry.id for page in pages for entry in page.entries]
                    self.assertEqual(len(expected), 65 if index and not options else 35)
                    self.assertEqual(len(set(expected)), len(expected))
                    current = pages[-1]
                    for original in reversed(pages[:-1]):
                        current = store.page_items(
                            limit=7, cursor=current.previous_cursor, backwards=True, **options
                        )
                        self.assertEqual(current.entries, original.entries)
                        self.assertEqual(current.next_cursor, original.next_cursor)
                        self.assertEqual(current.previous_cursor, original.previous_cursor)
                    self.assertIsNone(current.previous_cursor)

    def test_reverse_cursor_rejects_scope_generation_collection_and_invalid_direction(self):
        for store in self.stores():
            first = store.page_items(limit=7)
            second = store.page_items(limit=7, cursor=first.next_cursor)
            anchor = second.previous_cursor
            for cursor, code in (
                (replace(anchor, generation=anchor.generation + 1), "stale_page"),
                (replace(anchor, collection_id=str(uuid4())), "invalid_page_cursor"),
                (
                    replace(anchor, scope=(anchor.scope[0], SAVED_CATEGORY_ID, False)),
                    "invalid_page_cursor",
                ),
                (replace(anchor, position=0), "invalid_page_cursor"),
            ):
                with self.assertRaisesRegex(LibraryError, code):
                    store.page_items(limit=7, cursor=cursor, backwards=True)
            for backwards in (None, 1, "true"):
                with self.assertRaisesRegex(LibraryError, "invalid_page"):
                    store.page_items(cursor=anchor, backwards=backwards)
            for limit in (0, 65, True):
                with self.assertRaisesRegex(LibraryError, "invalid_page"):
                    store.page_items(backwards=True, limit=limit)
            args = ("Later mutation", SAVED_CATEGORY_ID, LogicalMessage.blank())
            token = store.prepare("create", *args)
            store.execute(token, "create", *args)
            for backwards, cursor in ((True, anchor), (False, first.next_cursor)):
                with self.assertRaisesRegex(LibraryError, "stale_page"):
                    store.page_items(cursor=cursor, backwards=backwards)

    def test_wire_round_trip_and_empty_scope_do_not_change_storage(self):
        for index, store in enumerate(self.stores()):
            dispatch = library_catalog_wire.dispatch if index else library_wire.dispatch
            before = {path: path.read_bytes() for path in self.root.glob("*.sqlite3")}
            first = json.loads(dispatch(store, '{"op":"page_items","limit":7}'))
            second = json.loads(
                dispatch(
                    store,
                    json.dumps({"op": "page_items", "limit": 7, "cursor": first["next_cursor"]}),
                )
            )
            previous = json.loads(
                dispatch(
                    store,
                    json.dumps(
                        {
                            "op": "page_items",
                            "limit": 7,
                            "cursor": second["previous_cursor"],
                            "backwards": True,
                        }
                    ),
                )
            )
            self.assertEqual(previous, first)
            empty = store.page_items(trashed=True)
            self.assertEqual(empty.entries, ())
            self.assertIsNone(empty.previous_cursor)
            self.assertIsNone(empty.next_cursor)
            with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
                dispatch(store, '{"op":"page_categories","backwards":true}')
            self.assertEqual(
                {path: path.read_bytes() for path in self.root.glob("*.sqlite3")}, before
            )

    def test_collection_tail_is_bounded_ordered_scoped_and_payload_free(self):
        for index, store in enumerate(self.stores()):
            options = (
                ({}, {"users_only": True}, {"category_id": SAVED_CATEGORY_ID}) if index else ({},)
            )
            for scope in options:
                expected = []
                current = store.page_items(limit=64, **scope)
                while True:
                    expected.extend(current.entries)
                    if current.next_cursor is None:
                        break
                    current = store.page_items(limit=64, cursor=current.next_cursor, **scope)
                with patch(
                    "custom_components.vestahome.library_records.LibraryRecords.item",
                    side_effect=AssertionError("No board payload read"),
                ):
                    tail = store.page_items(limit=7, backwards=True, **scope)
                self.assertEqual(tail.entries, tuple(expected[-7:]))
                self.assertIsNone(tail.next_cursor)
                self.assertIsNotNone(tail.previous_cursor)
                empty = store.page_items(backwards=True, trashed=True, **scope)
                self.assertEqual(empty.entries, ())
                self.assertIsNone(empty.previous_cursor)
                self.assertIsNone(empty.next_cursor)
                dispatch = library_catalog_wire.dispatch if index else library_wire.dispatch
                wire_tail = json.loads(
                    dispatch(
                        store,
                        json.dumps({"op": "page_items", "backwards": True, "limit": 7, **scope}),
                    )
                )
                self.assertEqual(
                    [entry["id"] for entry in wire_tail["entries"]],
                    [entry.id for entry in tail.entries],
                )
                self.assertIsNone(wire_tail["next_cursor"])
