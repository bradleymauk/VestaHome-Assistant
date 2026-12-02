"""One authorized snapshot for bounded board and category presentation pages."""

import json
import unittest
from unittest.mock import patch

from custom_components.vestahome import connected_library_wire as wire
from custom_components.vestahome.domain.library import LibraryError
from tests.test_connected_library import ConnectedLibraryFixture


class ConnectedCategoryPageTests(ConnectedLibraryFixture, unittest.TestCase):
    def page(self, actor="alice", **options):
        return self.request(actor, "items", presentation=True, include_categories=True, **options)

    def test_combined_snapshot_matches_separate_authorized_pages_for_every_role(self):
        self.create(name="Public")
        self.create(name="Private", private=True)
        deleted = self.create(name="Deleted private", private=True)
        self.execute("alice", "delete", self.item_arguments(deleted))
        for actor in self.actors:
            for users_only in (False, True):
                for trashed in (False, True):
                    with self.subTest(actor=actor, users_only=users_only, trashed=trashed):
                        combined = self.page(actor, users_only=users_only, trashed=trashed)
                        categories = combined.pop("category_page")
                        self.assertEqual(
                            combined,
                            self.request(
                                actor,
                                "items",
                                presentation=True,
                                users_only=users_only,
                                trashed=trashed,
                            ),
                        )
                        self.assertEqual(
                            categories,
                            self.request(
                                actor,
                                "categories",
                                presentation=True,
                                limit=64,
                                users_only=users_only,
                            ),
                        )
                        self.assertEqual(categories["generation"], combined["generation"])

    def test_board_and_counts_use_one_transaction_and_do_not_write(self):
        self.create()
        before = self.repository.database._path.read_bytes()
        original = self.repository._transaction
        with patch.object(self.repository, "_transaction", wraps=original) as transaction:
            self.page()
        self.assertEqual(transaction.call_count, 1)
        self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_controller_previews_match_the_bounded_page_in_one_transaction(self):
        self.create(name="One")
        self.create(name="Two")
        policy = self.request("controller", "policy")
        observation = {key: policy[key] for key in ("collection", "policy_revision")}
        original = self.repository._transaction
        with patch.object(self.repository, "_transaction", wraps=original) as transaction:
            page = self.page(
                "controller", users_only=True, preview_count=1, observation=observation
            )
        self.assertEqual(transaction.call_count, 1)
        self.assertEqual(page["observation"], observation)
        self.assertEqual(page["generation"], page["category_page"]["generation"])
        self.assertEqual(len(page["previews"]), 1)
        preview, entry = page["previews"][0], page["entries"][0]
        self.assertEqual(
            [preview[key] for key in ("id", "revision", "category_id")],
            [entry[key] for key in ("id", "revision", "category_id")],
        )
        with self.assertRaises(LibraryError) as failure:
            self.page("alice", preview_count=1)
        self.assertEqual(failure.exception.code, "connected_unauthorized")

    def test_deleted_observation_includes_recovery_metadata_in_the_same_read(self):
        record = self.create(name="Deleted snapshot")
        self.execute("alice", "delete", self.item_arguments(record))
        policy = self.request("controller", "policy")
        observation = {key: policy[key] for key in ("collection", "policy_revision")}
        original = self.repository._transaction
        with patch.object(self.repository, "_transaction", wraps=original) as transaction:
            page = self.page(
                "controller", trashed=True, observation=observation, include_permissions=True
            )
        self.assertEqual(transaction.call_count, 1)
        self.assertEqual(page["generation"], page["deleted_originals"]["generation"])
        self.assertTrue(page["entries"][0]["can_restore"])
        with self.assertRaises(LibraryError) as failure:
            self.page("controller", observation=observation | {"policy_revision": "999"})
        self.assertEqual(failure.exception.code, "connected_unauthorized")

    def test_rotation_sources_share_the_board_observation_transaction(self):
        policy = self.request("controller", "policy")
        observation = {key: policy[key] for key in ("collection", "policy_revision")}
        original = self.repository._transaction
        with patch.object(self.repository, "_transaction", wraps=original) as transaction:
            page = self.page(
                "controller", observation=observation, preview_count=4, rotation_sources=True
            )
        self.assertEqual(transaction.call_count, 1)
        blank = page["rotation_blank"]
        self.assertEqual(blank["generation"], page["category_page"]["generation"])
        self.assertEqual(blank["generation"], page["generation"])
        self.assertTrue(blank["immutable"])
        color = blank["excluded_source"]["id"]
        self.assertEqual(
            [row["id"] for row in page["previews"]],
            [row["id"] for row in page["entries"] if row["id"] != color][:4],
        )
        with self.assertRaises(LibraryError) as failure:
            self.page("controller", preview_count=4, rotation_sources=True)
        self.assertEqual(failure.exception.code, "invalid_page")

    def test_category_supplement_is_bounded_and_continues_with_existing_cursor(self):
        for index in range(65):
            self.execute("alice", "add_category", {"name": f"Folder {index:02d}"})
        first = self.page(users_only=True)["category_page"]
        self.assertEqual(len(first["entries"]), 64)
        self.assertIsNotNone(first["next_cursor"])
        second = self.request(
            "alice",
            "categories",
            presentation=True,
            users_only=True,
            cursor=first["next_cursor"],
            limit=32,
        )
        self.assertEqual(second["generation"], first["generation"])
        self.assertFalse(
            {row["id"] for row in first["entries"]} & {row["id"] for row in second["entries"]}
        )
        self.assertIsNone(second["next_cursor"])

        policy = self.request("controller", "policy")
        observation = {key: policy[key] for key in ("collection", "policy_revision")}
        combined = self.page("controller", users_only=True, observation=observation)[
            "category_page"
        ]
        self.assertEqual(combined["entries"], first["entries"] + second["entries"])
        self.assertIsNone(combined["next_cursor"])

    def test_carrier_budget_returns_explicit_null_without_changing_board_page(self):
        expected = self.request("alice", "items", presentation=True)
        budget = len(json.dumps(dict(version=2, result=expected), separators=(",", ":"))) + 40
        with patch.object(wire, "MAX_BYTES", budget):
            combined = self.page()
        self.assertIsNone(combined.pop("category_page"))
        self.assertEqual(combined, expected)

    def test_supplement_requires_boolean_presentation_request(self):
        for value in (None, 0, 1, "true", []):
            with self.subTest(value=value), self.assertRaises(LibraryError):
                self.request("alice", "items", presentation=True, include_categories=value)
        with self.assertRaises(LibraryError):
            self.request("alice", "items", include_categories=True)
        with self.assertRaises(LibraryError):
            self.request("alice", "categories", presentation=True, include_categories=True)

    def test_combined_page_uses_one_transaction_and_rechecks_authority(self):
        with patch.object(
            self.repository, "_transaction", wraps=self.repository._transaction
        ) as run:
            self.page()
            self.assertEqual(run.call_count, 1)
        from custom_components.vestahome import library_catalog_pages

        original = library_catalog_pages.categories

        def revoked(*args, **kwargs):
            page = original(*args, **kwargs)

            def revoke(value):
                value["computers"]["alice"]["approved"] = False

            from tests.test_connected_library import live

            self.roles.change(self.roles.read()["revision"], revoke, live)
            return page

        with patch.object(library_catalog_pages, "categories", side_effect=revoked):
            with self.assertRaises(LibraryError) as failure:
                self.page()
            self.assertEqual(failure.exception.code, "connected_unauthorized")

    def test_generation_mismatch_is_rejected_before_delivery(self):
        from dataclasses import replace

        from custom_components.vestahome import library_catalog_pages

        original = library_catalog_pages.categories

        def changed(*args, **kwargs):
            page = original(*args, **kwargs)
            return replace(page, generation=page.generation + 1)

        with patch.object(library_catalog_pages, "categories", side_effect=changed):
            with self.assertRaises(LibraryError):
                self.page()
