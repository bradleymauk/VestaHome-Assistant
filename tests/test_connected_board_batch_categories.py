"""Category reuse must retain strict validation and every collection guard."""

import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from custom_components.vestahome.connected_library_commands import ConnectedCommands
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_catalog_records import CatalogRecords
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_records import LibraryRecords
from tests import test_connected_board_batches as batches
from tests.test_connected_library import live


def distribute_categories(fixture, identities, count):
    """Seed through authorized commands within one disposable write transaction."""
    if not 1 <= count <= len(identities):
        raise ValueError("Invalid synthetic category count.")
    access = fixture.authority.capture(fixture.actors["alice"])

    def populate(catalog):
        commands = ConnectedCommands(
            catalog, access, new_id=fixture.repository.new_id, now=fixture.repository.now
        )
        categories = [SAVED_CATEGORY_ID]
        for index in range(1, count):
            arguments = dict(name=f"Synthetic category {index}")
            commands.admit("add_category", arguments)
            categories.append(commands.execute("add_category", arguments).id)
        for index, identity in enumerate(identities):
            category = categories[index % count]
            if category != SAVED_CATEGORY_ID:
                arguments = dict(identity=identity, revision=1, category_id=category)
                commands.admit("move", arguments)
                commands.execute("move", arguments)
        return categories

    return fixture.repository._transaction(populate, write=True, before_commit=live, access=access)


class BoardBatchCategoryTests(unittest.TestCase):
    def fixture(self):
        fixture = batches.ConnectedBoardBatchTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        return fixture

    def test_projection_and_generation_guards_with_one_four_and_sixty_four_categories(self):
        for count in (1, 4, 64):
            with self.subTest(categories=count):
                self.verify_projection(count)

    def verify_projection(self, count):
        fixture = self.fixture()
        identities = fixture.seed_details()
        distribute_categories(fixture, identities, count)
        expected = [
            fixture.request("alice", "get", identity=value, presentation=True)
            for value in identities
        ]
        query, category, guard = (
            fixture.repository._query,
            LibraryRecords.category_state,
            CatalogRecords.guard,
        )
        counts = dict(categories=0, guards=0)

        def checked_category(records, identity):
            counts["categories"] += 1
            return category(records, identity)

        def checked_guard(catalog):
            counts["guards"] += 1
            return guard(catalog)

        def measured(catalog, access, request):
            if request["op"] != "get_boards":
                return query(catalog, access, request)
            with (
                patch.object(LibraryRecords, "category_state", checked_category),
                patch.object(CatalogRecords, "guard", checked_guard),
            ):
                return query(catalog, access, request)

        with patch.object(fixture.repository, "_query", measured):
            result = json.loads(fixture.raw_details(identities))["result"]
        self.assertEqual(result["entries"], expected)
        self.assertEqual(counts["categories"], count)
        self.assertEqual(counts["guards"], 64)

    def test_new_read_rejects_corrupt_category_instead_of_reusing_prior_validation(self):
        fixture = self.fixture()
        identities = fixture.seed_details()
        categories = distribute_categories(fixture, identities, 4)
        fixture.raw_details(identities)
        with closing(sqlite3.connect(fixture.repository.database._path)) as connection:
            connection.execute(
                "UPDATE categories SET name_key=? WHERE id=?", (b"invalid-key", categories[1])
            )
            connection.commit()
        with self.assertRaises(LibraryStorageError):
            fixture.raw_details(identities)

    def test_changed_collection_generation_still_rejects_and_releases_the_read_scope(self):
        fixture = self.fixture()
        identities = fixture.seed_details()
        before = fixture.repository.database._path.read_bytes()
        original = CatalogRecords.guard
        calls, records = [], []

        def changed(catalog):
            calls.append(1)
            records.append(catalog.records)
            if len(calls) == 2:
                catalog.records.generation += 1
            return original(catalog)

        with (
            patch.object(CatalogRecords, "guard", changed),
            self.assertRaisesRegex(LibraryError, "stale_generation"),
        ):
            fixture.raw_details(identities)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(row._detail_read_cache is None for row in records))
        self.assertEqual(fixture.repository.database._path.read_bytes(), before)
