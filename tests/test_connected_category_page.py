"""One authorized snapshot for bounded board and category presentation pages."""

import json
import unittest
from unittest.mock import patch

from custom_components.vestahome import connected_library_wire as wire
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.library_catalog_records import CatalogRecords
from custom_components.vestahome.library_database import LibraryStorageError
from tests.test_connected_library import CANDLE, ConnectedLibraryFixture


class ConnectedCategoryPageTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_shared_category_lifecycle_preserves_both_products_and_original_receipt(self):

        def category(name):
            return self.execute("controller", "add_category", {"name": name})["references"][0][0]

        first, second = category("Shared first"), category("Shared second")
        rename = dict(identity=first, revision="1", name="Shared renamed")
        self.execute("controller", "rename_category", rename)
        with self.assertRaises(LibraryError) as stale:
            self.execute("controller", "rename_category", rename)
        self.assertEqual(stale.exception.code, "stale_revision")
        before = self.request("controller", "categories", presentation=True, limit=64)
        order = [row["id"] for row in before["entries"]]
        left, right = order.index(first), order.index(second)
        order[left], order[right] = order[right], order[left]
        self.execute(
            "controller",
            "reorder_categories",
            dict(identities=order, generation=self.generation()),
        )
        for product in ({}, {"product": "Note"}):
            entries = self.request("controller", "categories", limit=64, **product)["entries"]
            self.assertEqual(
                [row["id"] for row in entries if row["id"] in {first, second}], [second, first]
            )
            self.assertEqual(
                next(row["name"] for row in entries if row["id"] == first), "Shared renamed"
            )

        flagship = self.execute(
            "controller",
            "create",
            dict(name="Flagship member", category_id=first, message=self.message),
        )["references"][0][0]
        create = dict(
            command="create",
            product="Note",
            generation=self.generation(),
            arguments=dict(
                name="Note member", category_id=first, message=NoteMessage.blank().to_data()
            ),
        )
        note_token = self.request("controller", "prepare", **create)["token"]
        note = self.request("controller", "execute", **create, token=note_token, confirmed=True)[
            "references"
        ][0][0]
        current = self.request("controller", "get_category", identity=first)
        delete = dict(identity=first, revision=current["revision"], generation=self.generation())
        with self.assertRaises(LibraryError) as nonempty:
            self.execute("controller", "delete_category", delete | {"disposition": "empty"})
        self.assertEqual(nonempty.exception.code, "category_not_empty")
        args = delete | {"disposition": "keep"}
        prepared, generation = self.prepare("controller", "delete_category", args)
        request = dict(
            command="delete_category",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=True,
            delta=1,
        )
        with (
            patch.object(
                CatalogRecords, "get", autospec=True, side_effect=CatalogRecords.get
            ) as reads,
            patch.object(
                CatalogRecords,
                "category_members",
                autospec=True,
                side_effect=CatalogRecords.category_members,
            ) as membership,
        ):
            receipt = self.request("controller", "execute", **request)
        self.assertEqual([call.args[1] for call in reads.call_args_list], [COLOR_FIELD])
        self.assertEqual(membership.call_count, 1)
        self.assertNotIn("delta", receipt)
        self.assertEqual(receipt["affected"], 2)
        self.repository = ConnectedLibraryRepository(self.repository.database._path, self.text)
        self.repository.validate_startup()
        with patch.object(CatalogRecords, "category_members", side_effect=AssertionError):
            self.assertEqual(
                self.request("controller", "reconcile", token=prepared["token"]), receipt
            )
            self.assertEqual(self.request("controller", "execute", **request), receipt)
        self.assertEqual(self.generation(), receipt["generation"])
        for identity, product in ((flagship, {}), (note, {"product": "Note"})):
            board = self.request("controller", "get", identity=identity, **product)
            self.assertEqual(board["category_id"], SAVED_CATEGORY_ID)
            self.assertFalse(board["trashed"])

    def test_linked_replacement_invalidates_delta_and_rolls_back_with_its_original(self):
        category, revision = self.execute("controller", "add_category", {"name": "Linked"})[
            "references"
        ][0]

        def removal():
            generation = self.generation()
            arguments = dict(
                identity=category, revision=revision, generation=generation, disposition="keep"
            )
            command = dict(command="delete_category", generation=generation, arguments=arguments)
            token = self.request("controller", "prepare", **command)["token"]
            return dict(command, token=token, confirmed=True, delta=1)

        stale = removal()
        review = self.request("controller", "review_original", identity=CANDLE)
        replacement = self.execute(
            "controller",
            "replace_original",
            dict(review=review, message=self.message),
            confirmed=True,
        )["references"][0]
        self.execute(
            "controller",
            "move",
            dict(identity=replacement[0], revision=replacement[1], category_id=category),
        )
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            self.request("controller", "execute", **stale)
        self.assertIsNone(self.request("controller", "reconcile", token=stale["token"]))
        original = self.request("controller", "get", identity=CANDLE)
        self.assertNotEqual(original["category_id"], category)
        request = removal()
        path = self.repository.database._path
        before = path.read_bytes()
        with (
            patch.object(self.repository, "_before_commit", side_effect=OSError),
            self.assertRaises(LibraryStorageError),
        ):
            self.request("controller", "execute", **request)
        self.assertEqual(path.read_bytes(), before)
        self.assertIsNone(self.request("controller", "reconcile", token=request["token"]))
        receipt = self.request("controller", "execute", **request)
        self.assertNotIn("delta", receipt)
        self.assertEqual(receipt["affected"], 1)
        self.repository = ConnectedLibraryRepository(path, self.text)
        self.repository.validate_startup()
        changed = self.request("controller", "get", identity=CANDLE)
        self.assertEqual(int(changed["revision"]), int(original["revision"]) + 1)
        self.assertEqual(changed["category_id"], original["category_id"])
        saved = self.request("controller", "get", identity=replacement[0])
        self.assertEqual(saved["category_id"], SAVED_CATEGORY_ID)
        self.assertEqual(saved["catalog_asset_id"], CANDLE)

    def test_note_observation_shares_the_board_snapshot_and_preserves_authority(self):
        self.create(name="Flagship excluded from Note counts")
        self.create(name="Second Flagship excluded from Note counts")
        create = dict(
            command="create",
            product="Note",
            generation=self.generation(),
            arguments=dict(
                name="Note Board",
                category_id=SAVED_CATEGORY_ID,
                message=NoteMessage.blank().to_data(),
            ),
        )
        token = self.request("alice", "prepare", **create)["token"]
        identity = self.request("alice", "execute", **create, token=token, confirmed=True)[
            "references"
        ][0][0]
        policy = self.request("controller", "policy")
        observation = {key: policy[key] for key in ("collection", "policy_revision")}
        options = dict(
            product="Note",
            include_categories=True,
            observation=observation,
            rotation_sources=True,
            preview_count=1,
        )
        original = self.repository._transaction
        with patch.object(self.repository, "_transaction", wraps=original) as transaction:
            page = self.request("controller", "items", **options)
        self.assertEqual(transaction.call_count, 1)
        self.assertEqual(page["observation"], observation)
        self.assertEqual(page["product"], "Note")
        self.assertEqual(page["generation"], page["category_page"]["generation"])
        self.assertEqual([row["id"] for row in page["entries"]], [identity])
        self.assertEqual(page["category_page"]["counts"]["active"], "1")
        blank = page["rotation_blank"]
        self.assertEqual(blank["generation"], page["generation"])
        self.assertEqual(blank["message"], NoteMessage.blank().to_data())
        self.assertIsNone(blank["excluded_source"])
        self.assertEqual([row["id"] for row in page["previews"]], [identity])
        self.assertEqual(page["previews"][0]["device_type"], "Note")
        for invalid in (
            {"preview_count": 5},
            {"preview_count": True},
            {"rotation_sources": False},
            {"include_categories": False},
            {"trashed": True},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(LibraryError) as failure:
                self.request("controller", "items", **(options | invalid))
            self.assertEqual(failure.exception.code, "invalid_page")
        self.assertNotIn("deleted_originals", page)
        for product, saved_count in (({}, "2"), ({"product": "Note"}, "1")):
            with self.subTest(product=product):
                rail = self.request(
                    "controller", "board_category_counts", **(observation | product)
                )
                categories = self.request("controller", "categories", limit=64, **product)
                self.assertEqual(rail["generation"], page["generation"])
                self.assertEqual(rail["saved_active"], saved_count)
                self.assertEqual(
                    rail["entries"],
                    {row["id"]: row["active_count"] for row in categories["entries"]},
                )
        for who, proof in (
            ("alice", observation),
            ("controller", observation | {"policy_revision": "999"}),
        ):
            with self.assertRaises(LibraryError) as failure:
                self.request(who, "items", **(options | {"observation": proof}))
            self.assertEqual(failure.exception.code, "connected_unauthorized")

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

    def test_deleted_observation_includes_selected_recovery_permissions_in_the_same_read(self):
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
        self.assertNotIn("deleted_originals", page)
        self.assertEqual(page["generation"], page["category_page"]["generation"])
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

    def test_rotation_source_navigation_can_read_metadata_without_previews(self):
        policy = self.request("controller", "policy")
        observation = {key: policy[key] for key in ("collection", "policy_revision")}
        original = self.repository._transaction
        with patch.object(self.repository, "_transaction", wraps=original) as transaction:
            page = self.page("controller", observation=observation, rotation_sources=True)
        self.assertEqual(transaction.call_count, 1)
        self.assertNotIn("previews", page)
        self.assertEqual(page["rotation_blank"]["generation"], page["generation"])
        self.assertEqual(page["category_page"]["generation"], page["generation"])
        with self.assertRaises(LibraryError) as failure:
            self.page("controller", observation=observation, rotation_sources=True, trashed=True)
        self.assertEqual(failure.exception.code, "invalid_page")

    def test_category_supplement_is_bounded_and_continues_with_existing_cursor(self):
        for index in range(65):
            self.execute("alice", "add_category", {"name": f"Folder {index:02d}"})
        policy = self.request("controller", "policy")
        observation = {key: policy[key] for key in ("collection", "policy_revision")}
        products = [
            dict(scope, presentation=True, users_only=True) for scope in ({}, {"product": "Note"})
        ]
        for product in products:
            with self.subTest(product=product):
                items = dict(include_categories=True, **product)
                first = self.request("alice", "items", **items)["category_page"]
                self.assertEqual(len(first["entries"]), 64)
                self.assertIsNotNone(first["next_cursor"])
                second = self.request(
                    "alice", "categories", cursor=first["next_cursor"], limit=32, **product
                )
                self.assertEqual(second["generation"], first["generation"])
                self.assertTrue(second["entries"])
                self.assertFalse(
                    {row["id"] for row in first["entries"]}
                    & {row["id"] for row in second["entries"]}
                )
                self.assertIsNone(second["next_cursor"])
                combined = self.request("controller", "items", observation=observation, **items)[
                    "category_page"
                ]
                self.assertEqual(combined["entries"], first["entries"] + second["entries"])
                self.assertIsNone(combined["next_cursor"])

        from dataclasses import replace

        from custom_components.vestahome import library_catalog_pages

        read_categories = library_catalog_pages.categories

        def changed(catalog, **options):
            page = read_categories(catalog, **options)
            return replace(page, generation=page.generation + 1) if options["cursor"] else page

        for product in products:
            with (
                self.subTest(product=product),
                patch.object(library_catalog_pages, "categories", side_effect=changed),
                self.assertRaises(LibraryError) as stale,
            ):
                self.request(
                    "controller",
                    "items",
                    observation=observation,
                    include_categories=True,
                    **product,
                )
            self.assertEqual(stale.exception.code, "stale_generation")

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


class ReleaseRotationSourceCounts(ConnectedLibraryFixture, unittest.TestCase):
    @staticmethod
    def catalog_text():
        from custom_components.vestahome.library_installation import packaged_catalog

        return packaged_catalog()

    def test_board_and_supplement_cursors_are_bound_to_the_same_product_and_query(self):
        from custom_components.vestahome import connected_library_product_reads

        self.execute("alice", "add_category", {"name": "Third category"})
        for product in ("Flagship", "Note"):
            for index in range(2):
                self.create_product_board("alice", f"{product} {index}", product)

        # Force a continuation without filling a whole rail with test categories.
        with patch.object(connected_library_product_reads, "PAGE_SIZE", 1):
            for users_only in (False, True):
                prefix = "catalog-user-" if users_only else "catalog-"
                queries = {
                    "Flagship": dict(presentation=True, users_only=users_only),
                    "Note": dict(product="Note", presentation=True, users_only=users_only),
                }
                for product, query in queries.items():
                    other = next(value for key, value in queries.items() if key != product)
                    page = self.request("alice", "items", limit=1, include_categories=True, **query)
                    for op, first in (("items", page), ("categories", page["category_page"])):
                        with self.subTest(product=product, op=op, users_only=users_only):
                            cursor = first["next_cursor"]
                            expected = [prefix + op, None, False, product]
                            self.assertEqual(cursor["scope"], expected)
                            follow = dict(limit=1, cursor=cursor)
                            second = self.request("alice", op, **follow, **query)
                            self.assertNotEqual(
                                first["entries"][0]["id"], second["entries"][0]["id"]
                            )
                            if op == "items":
                                self.assertEqual(second["previous_cursor"]["scope"], expected)
                            with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                                self.request("alice", op, **follow, **other)
                            for legacy in (expected[:-1], [op, *expected[1:]]):
                                with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                                    self.request(
                                        "alice", op, cursor=cursor | {"scope": legacy}, **query
                                    )

    def test_saved_rails_are_the_authorized_source_totals_before_color_field_loads(self):
        self.create("bob", "Peer private", private=True)
        for product in ("Flagship", "Note"):
            for index in range(2):
                self.create_product_board("alice", f"{product} {index}", product)

        for actor, extra in (("alice", 0), ("bob", 1)):
            for product in ("Note", "Flagship"):
                with self.subTest(actor=actor, product=product):
                    options = {"product": "Note"} if product == "Note" else {}
                    all_boards, sources = (
                        self.request(
                            actor,
                            "items",
                            limit=2,
                            include_categories=True,
                            presentation=True,
                            users_only=users_only,
                            **options,
                        )
                        for users_only in (False, True)
                    )
                    self.assertEqual(all_boards["generation"], sources["generation"])
                    self.assertNotIn(COLOR_FIELD, [row["id"] for row in all_boards["entries"]])
                    self.assertIsNotNone(all_boards["next_cursor"])
                    total = 2 + (extra if product == "Flagship" else 0)
                    for result, originals in ((all_boards, 1), (sources, 0)):
                        rail = result["category_page"]
                        self.assertEqual(rail["generation"], result["generation"])
                        self.assertEqual(int(rail["counts"]["active"]), total + originals)
                        counts = {row["id"]: int(row["active_count"]) for row in rail["entries"]}
                        self.assertEqual(counts.pop(SAVED_CATEGORY_ID), total)
                        self.assertEqual(list(counts.values()), [originals])
