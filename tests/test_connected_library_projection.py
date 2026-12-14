"""Presentation pages/counts obey the existing role kernel before pagination."""

import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from custom_components.vestahome import library_catalog_pages
from custom_components.vestahome.domain.connected_access import Resource, evaluate
from tests.test_connected_library import ConnectedLibraryFixture


class ConnectedLibraryProjectionTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_controller_can_review_and_delete_private_saved_boards(
        self,
    ):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
        from custom_components.vestahome.domain.library import LibraryError

        public = self.create("bob", "Visible saved")
        private = self.create("bob", "Private saved", True)
        page = self.request(
            "controller",
            "items",
            presentation=True,
            users_only=True,
            include_details=True,
            recent=True,
        )
        self.assertEqual({entry["id"] for entry in page["entries"]}, {public["id"], private["id"]})
        self.assertIn("captured_utc", page["entries"][0])
        self.assertEqual(
            self.request("controller", "get_category", identity=SAVED_CATEGORY_ID)["name"], "Saved"
        )
        self.assertEqual(self.request("controller", "deleted_originals")["entries"], [])
        current = self.request("controller", "get", identity=private["id"], presentation=True)
        self.assertEqual(current["ownership"], private["ownership"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("admin", "get", identity=private["id"], presentation=True)
        self.execute("controller", "delete", self.item_arguments(current))
        self.assertTrue(
            self.request("controller", "get", identity=private["id"], presentation=True)["trashed"]
        )
        variant = self.request(
            "controller",
            "get_original_variant",
            identity="b34fa6e0-4d76-4fcb-9f82-51dad74b0001",
            color="Red",
        )
        self.assertEqual(variant["color"], "Red")

    def test_linked_aliases_change_visibility_without_rewriting_the_creator(self):
        from tests.test_connected_library import live

        item = self.create("bob", "Linked private", True)
        before = self.request("alice", "items", presentation=True)
        self.assertNotIn(item["id"], {entry["id"] for entry in before["entries"]})
        value = self.roles.read()
        source = value["computers"]["bob"]["group"]
        target = value["computers"]["alice"]["group"]
        self.roles.change(
            value["revision"], lambda document: document["aliases"].update({source: target}), live
        )
        after = self.request("alice", "items", presentation=True)
        self.assertIn(item["id"], {entry["id"] for entry in after["entries"]})
        current = self.request("alice", "get", identity=item["id"])
        self.assertEqual(current["ownership"], item["ownership"])
        self.assertEqual(current["ownership"]["creator_computer"], "bob")

    def test_visible_pages_and_counts_match_the_kernel_for_every_role_and_controller(self):
        self.create("alice", "Alice private", True)
        self.create("bob", "Bob private", True)
        self.create("bob", "Bob public")
        for actor, private, name in (
            ("alice", True, "Own archive"),
            ("bob", False, "Peer archive"),
            ("bob", True, "Secret archive"),
        ):
            item = self.create(actor, name, private)
            self.execute(actor, "delete", self.item_arguments(item))

        for actor in ("alice", "owner", "admin", "controller"):
            with self.subTest(actor=actor):
                access = self.authority.capture(self.actors[actor])
                for deleted in (False, True):
                    raw = self.request(actor, "items", trashed=deleted, limit=64)
                    expected = set()
                    saved = 0
                    for entry in raw["entries"]:
                        ownership = entry["ownership"]
                        resource = Resource(
                            "CatalogOriginal" if entry["is_original"] else "LibraryItem",
                            access.owner(ownership["owner_group"]) if ownership else None,
                            ownership["private"] if ownership else False,
                            deleted,
                            entry["id"] if entry["is_original"] else None,
                        )
                        if evaluate(access.principal, "View", resource) == "Allowed":
                            expected.add(entry["id"])
                            saved += not entry["is_original"]
                    found, cursor = set(), None
                    while True:
                        page = self.request(
                            actor,
                            "items",
                            trashed=deleted,
                            presentation=True,
                            limit=1,
                            cursor=cursor,
                        )
                        for entry in page["entries"]:
                            self.assertNotIn(entry["id"], found)
                            found.add(entry["id"])
                        cursor = page["next_cursor"]
                        if cursor is None:
                            break
                    self.assertEqual(found, expected)
                    categories = self.request(actor, "categories", presentation=True)
                    self.assertEqual(
                        int(categories["counts"]["deleted" if deleted else "active"]), len(found)
                    )
                    self.assertEqual(
                        int(categories["counts"]["saved_deleted" if deleted else "saved_active"]),
                        saved,
                    )

    def test_deleted_recent_metadata_carries_rank_order_without_payload(self):
        first = self.create("alice", "Older rank")
        second = self.create("alice", "Newer rank")
        for day, board in enumerate((second, first), start=1):
            with patch.object(
                self.repository, "now", return_value=datetime(2026, 1, day, tzinfo=UTC)
            ):
                self.execute("alice", "delete", self.item_arguments(board))
        recent = self.request("alice", "items", presentation=True, trashed=True, recent=True)
        ranked = self.request("alice", "items", presentation=True, trashed=True)
        self.assertEqual([row["id"] for row in recent["entries"]], [first["id"], second["id"]])
        proved = sorted(recent["entries"], key=lambda row: (-int(row["catalog_rank"]), row["id"]))
        self.assertEqual([row["id"] for row in proved], [row["id"] for row in ranked["entries"]])
        self.assertTrue(all("message" not in row for row in proved))

    def test_category_page_reads_bundled_counts_once(self):
        calls = []
        categories = library_catalog_pages.categories

        def traced(catalog, **options):
            catalog.connection.set_trace_callback(calls.append)
            try:
                return categories(catalog, **options)
            finally:
                catalog.connection.set_trace_callback(None)

        with patch.object(library_catalog_pages, "categories", side_effect=traced):
            page = self.request("owner", "categories", presentation=True)
        self.assertGreater(len(page["entries"]), 1)
        self.assertEqual(
            sum("count(*) FROM catalog_overlays WHERE purged=0" in sql for sql in calls),
            1,
        )
        self.assertEqual(
            sum(int(row["active_count"]) for row in page["entries"]), int(page["counts"]["active"])
        )

    def test_presentation_flag_is_strict_and_full_snapshot_remains_explicit(self):
        item = self.create("bob", "Hidden from HA", True)
        raw = self.request("controller", "items")
        self.assertIn(item["id"], {entry["id"] for entry in raw["entries"]})
        view = self.request("controller", "items", presentation=True)
        self.assertIn(item["id"], {entry["id"] for entry in view["entries"]})
        from custom_components.vestahome.domain.library import LibraryError

        for invalid in (None, 1, "true", []):
            with self.assertRaises(LibraryError):
                self.request("controller", "items", presentation=invalid)
