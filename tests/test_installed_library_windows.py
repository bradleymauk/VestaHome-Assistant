"""Bounded bidirectional role-aware Library windows on fresh schema 17."""

import unittest
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import ConnectedLibraryFixture

PRODUCTS = ({}, {"product": "Note"})


class InstalledLibraryWindowTests(ConnectedLibraryFixture, unittest.TestCase):
    def create_repository(self, path, _text):
        self.path = path.parent / "content" / path.name
        owner = InstallationRepository(self.path)
        owner.validate_startup()
        return owner.repository

    def board(self, product, name, actor="alice"):
        frame = (NoteMessage if product else LogicalMessage).blank().to_data()
        request = dict(
            **product,
            generation=self.generation(),
            command="create",
            arguments=dict(
                name=name, category_id=SAVED_CATEGORY_ID, message=frame, private=actor == "bob"
            ),
        )
        token = self.request(actor, "prepare", **request)["token"]
        return self.request(actor, "execute", **request, token=token, confirmed=False)[
            "references"
        ][0][0]

    def read(self, product, op="items", *, combined=False, **query):
        return self.request(
            "alice", op, presentation=True, users_only=not combined, **product, **query
        )

    def test_restricted_scope_defaults_and_rejected_aliases(self):
        self.board({"product": "Note"}, "Private sample", actor="bob")
        self.assertEqual(self.request("alice", "items", product="Note")["entries"], [])
        for product in PRODUCTS:
            for op in ("items", "categories"):
                for flag in ("presentation", "users_only"):
                    with self.assertRaisesRegex(LibraryError, "invalid_page"):
                        self.request("alice", op, **product, **{flag: 1})
                with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
                    self.request("alice", op, **product, include_originals=True)
        for view in ("recent", "trashed"):
            with self.assertRaisesRegex(LibraryError, "invalid_page"):
                self.read({"product": "Note"}, combined=True, **{view: True})

    def test_saved_and_combined_windows_round_trip_without_frames_or_writes(self):
        for product in PRODUCTS:
            with self.subTest(product=product):
                fresh = self.read(product)
                self.assertEqual(fresh["entries"], [])
                self.assertEqual(self.read(product, "categories")["counts"]["saved_active"], "0")
                visible = [self.board(product, f"Window {index}") for index in range(70)]
                self.board(product, "Another group's private Board", actor="bob")
                before = self.path.read_bytes()
                with patch.object(LibraryRecords, "item", side_effect=AssertionError("Frame read")):
                    for combined in (False, True):
                        options = dict(combined=combined, limit=7)
                        first = self.read(product, **options)
                        self.assertIsNone(first["previous_cursor"])
                        pages = [first]
                        while cursor := pages[-1]["next_cursor"]:
                            self.assertEqual(len(pages[-1]["entries"]), 7)
                            pages.append(self.read(product, cursor=cursor, **options))
                        identities = [row["id"] for page in pages for row in page["entries"]]
                        self.assertCountEqual(
                            identities, [*visible, COLOR_FIELD] if combined else visible
                        )
                        current = pages[-1]
                        tail = self.read(product, backwards=True, **options)
                        self.assertEqual([row["id"] for row in tail["entries"]], identities[-7:])
                        self.assertIsNone(tail["next_cursor"])
                        for original in reversed(pages[:-1]):
                            current = self.read(
                                product,
                                cursor=current["previous_cursor"],
                                backwards=True,
                                **options,
                            )
                            self.assertEqual(current, original)
                    rail = self.read(product, "categories", limit=1)
                    counts = rail["counts"]
                    self.assertEqual(counts["saved_active"], "70")
                    self.assertEqual(counts["saved_deleted"], "0")
                    self.assertEqual(len(rail["entries"]), 1)
                    cursor = rail["next_cursor"]
                    self.assertIsNotNone(cursor)
                    categories = rail["entries"][:]
                    while cursor:
                        page = self.read(product, "categories", limit=1, cursor=cursor)
                        self.assertEqual(page["counts"], counts)
                        self.assertEqual(len(page["entries"]), 1)
                        categories.extend(page["entries"])
                        cursor = page["next_cursor"]
                    self.assertEqual(sum(int(row["active_count"]) for row in categories), 70)
                    empty = self.read(product, trashed=True, backwards=True, limit=7)
                    self.assertEqual(empty["entries"], [])
                    self.assertIsNone(empty["next_cursor"])
                    self.assertIsNone(empty["previous_cursor"])
                self.assertEqual(self.path.read_bytes(), before)

    def test_cursor_refuses_other_projection_product_collection_and_generation(self):
        for product in PRODUCTS:
            for index in range(3):
                self.board(product, f"Cursor {index}")
        for product in PRODUCTS:
            with self.subTest(product=product):
                first = self.read(product, limit=1)
                second = self.read(product, limit=1, cursor=first["next_cursor"])
                anchor = second["previous_cursor"]
                category = self.read(product, "categories", limit=1)["next_cursor"]
                self.assertIsNotNone(category)
                before = self.path.read_bytes()
                alternate = PRODUCTS[0] if product else PRODUCTS[1]
                with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                    self.read(alternate, limit=1, cursor=anchor, backwards=True)
                with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                    self.read(alternate, "categories", cursor=category)
                with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                    self.read(product, cursor=category)
                with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                    self.read(product, "categories", cursor=anchor)
                for override in (
                    {"category_id": SAVED_CATEGORY_ID},
                    {"trashed": True},
                    {"recent": True},
                    {"combined": True},
                    {"cursor": anchor | {"collection_id": str(uuid4())}},
                    {"cursor": anchor | {"position": "0"}},
                ):
                    with self.subTest(override=override):
                        filters = dict(cursor=anchor, backwards=True, limit=1) | override
                        with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                            self.read(product, **filters)
                for invalid in (None, 1, "true"):
                    with self.assertRaisesRegex(LibraryError, "invalid_page"):
                        self.read(product, cursor=anchor, backwards=invalid)
                for invalid in (0, 65, True):
                    with self.assertRaisesRegex(LibraryError, "invalid_page"):
                        self.read(product, limit=invalid)
                with self.assertRaisesRegex(LibraryError, "invalid_page"):
                    self.read(product, cursor=anchor, include_categories=True)
                with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
                    self.read(product, "categories", backwards=True)
                self.assertEqual(self.path.read_bytes(), before)
                self.board(product, "Later")
                for op, options in (
                    ("items", {"cursor": anchor, "backwards": True}),
                    ("items", {"cursor": first["next_cursor"]}),
                    ("categories", {"cursor": category}),
                ):
                    self.assertEqual(
                        self.read(product, op, **options),
                        {"product": product.get("product", "Flagship"), "status": "stale"},
                    )

    def test_embedded_category_rail_uses_the_admitted_product_and_original_scope(self):
        visible = [self.board(product, "Visible sample") for product in PRODUCTS]
        for product in PRODUCTS:
            self.board(product, "Another group's private Board", actor="bob")

        with patch.object(LibraryRecords, "item", side_effect=AssertionError("Frame read")):
            for product, identity in zip(PRODUCTS, visible, strict=True):
                for combined in (False, True):
                    with self.subTest(product=product, combined=combined):
                        page = self.read(product, combined=combined, include_categories=True)
                        rail = self.read(product, "categories", combined=combined)
                        self.assertEqual(page["category_page"], rail)
                        self.assertEqual(page["generation"], rail["generation"])
                        self.assertCountEqual(
                            [row["id"] for row in page["entries"]],
                            [identity, COLOR_FIELD] if combined else [identity],
                        )
                        self.assertEqual(rail["counts"]["active"], str(1 + combined))
