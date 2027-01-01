"""Presentation pages/counts obey the existing role kernel before pagination."""

import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from custom_components.vestahome import library_catalog_pages
from custom_components.vestahome.connected_board_savers import capture_from_library
from custom_components.vestahome.domain.connected_access import Resource, evaluate
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import ConnectedLibraryFixture


class ConnectedLibraryProjectionTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_archive_permissions_match_exact_visibility_and_write_admission_for_both_products(
        self,
    ):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID

        for frame, scope in (
            (LogicalMessage.blank(), {}),
            (NoteMessage.blank(), {"product": "Note"}),
        ):
            with self.subTest(product=scope.get("product", "Flagship")):
                self._check_archive_permissions(frame, scope, SAVED_CATEGORY_ID)

    def _check_archive_permissions(self, frame, scope, category):
        def mutate(command, arguments, actor="alice", *, prepared_only=False):
            request = dict(command=command, arguments=arguments, generation=self.generation())
            permit = self.request(actor, "prepare", **request, **scope)
            if prepared_only:
                return permit
            receipt = self.request(
                actor, "execute", token=permit["token"], confirmed=False, **request, **scope
            )
            return receipt, permit["token"]

        created, _ = mutate(
            "create",
            dict(
                name="Private archive", category_id=category, message=frame.to_data(), private=True
            ),
        )
        identity, revision = created["references"][0]
        deleted, _ = mutate("delete", dict(identity=identity, revision=revision))
        identity, revision = deleted["references"][0]
        page = dict(trashed=True, include_details=True, include_permissions=True)
        if not scope:
            page.update(presentation=True, users_only=True)

        def row(actor):
            return next(
                (
                    entry
                    for entry in self.request(actor, "items", **page, **scope)["entries"]
                    if entry["id"] == identity
                ),
                None,
            )

        owner = row("alice")
        self.assertEqual(owner["revision"], revision)
        for action in ("privacy", "restore", "purge"):
            self.assertTrue(owner["can_" + action])
        for action in ("rename", "recategorize", "delete", "copy", "set_tags"):
            self.assertFalse(owner["can_" + action])
        self.assertIsNone(row("bob"))
        self.assertIsNone(row("admin"))
        self.assertFalse(row("controller")["can_privacy"])
        exact = dict(identity=identity, expected_revision=revision)
        arguments = dict(identity=identity, revision=revision, private=False)
        for actor in ("bob", "admin"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.request(actor, "get", **exact, **scope)
        for actor in ("bob", "admin", "controller"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                mutate("set_privacy", arguments, actor, prepared_only=True)
        self.assertEqual(self.request("alice", "get", **exact, **scope)["message"], frame.to_data())

        receipt, token = mutate("set_privacy", arguments)
        self.assertEqual(self.request("alice", "reconcile", token=token, **scope), receipt)
        self.assertEqual(row("admin")["revision"], receipt["references"][0][1])
        self.assertFalse(row("admin")["can_privacy"])

    def test_saved_source_attribution_checks_authority_before_reading_either_frame(self):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID

        owner = self.authority.capture(self.actors["alice"])
        peer = self.authority.capture(self.actors["bob"])
        controller = self.authority.capture(self.actors["controller"])
        for product, message, fields in (
            ("Flagship", LogicalMessage.blank(), {}),
            ("Note", NoteMessage.blank(), {"product": "Note"}),
        ):
            with self.subTest(product=product):
                arguments = dict(
                    name=f"Private {product}",
                    category_id=SAVED_CATEGORY_ID,
                    message=message.to_data(),
                    private=True,
                )
                request = dict(command="create", arguments=arguments, generation=self.generation())
                permit = self.request("alice", "prepare", **request, **fields)
                committed = self.request(
                    "alice", "execute", token=permit["token"], confirmed=False, **request, **fields
                )
                identity = committed["references"][0][0]
                with patch.object(
                    LibraryRecords, "item", side_effect=AssertionError("Unauthorized frame read")
                ):
                    self.assertIsNone(
                        capture_from_library(self.repository, peer, identity, message)
                    )
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        capture_from_library(self.repository, controller, identity, message)
                self.assertIsNotNone(
                    capture_from_library(self.repository, owner, identity, message)
                )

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

    def test_group_change_before_attribution_retires_the_private_reply(self):
        from tests.test_connected_library import live

        item = self.create("alice", "Private before group change", True)
        query = self.repository.query

        def move_computer(access, request):
            result = query(access, request)
            self.assertEqual(result["message"], item["message"])

            def change(document):
                document["computers"]["alice"]["group"] = document["computers"]["bob"]["group"]

            self.roles.change(access.revision, change, live)
            return result

        with (
            patch.object(self.repository, "query", side_effect=move_computer),
            self.assertRaisesRegex(LibraryError, "connected_policy_changed"),
        ):
            self.request("alice", "get", identity=item["id"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "get", identity=item["id"])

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
                    all_rows = self.request("controller", "items", trashed=deleted, limit=64)
                    expected = set()
                    saved = 0
                    for entry in all_rows["entries"]:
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
                    raw = self.request(actor, "items", trashed=deleted, limit=64)
                    self.assertEqual({row["id"] for row in raw["entries"]}, expected)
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

    def test_deleted_mixed_and_user_only_pages_reject_corrupt_user_captures(self):
        from custom_components.vestahome.library_database import LibraryStorageError

        item = self.create()
        self.execute("alice", "delete", self.item_arguments(item))
        access = self.authority.capture(self.actors["controller"])

        def corrupt(catalog):
            catalog.connection.execute(
                "UPDATE main.items SET captured_utc=? WHERE id=?", ("x" * 41, item["id"])
            )
            catalog.records.changed = True

        self.repository._transaction(corrupt, access=access, write=True, before_commit=lambda: None)
        for users_only in (False, True):
            with self.subTest(users_only=users_only), self.assertRaises(LibraryStorageError):
                self.request(
                    "admin",
                    "items",
                    trashed=True,
                    users_only=users_only,
                    include_details=True,
                    presentation=True,
                )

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
