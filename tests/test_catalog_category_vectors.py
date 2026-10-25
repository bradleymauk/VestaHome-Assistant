"""Independent consumer of the pinned catalog category reference cases."""

import json
import unittest
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from custom_components.vestahome.domain.catalog_library import MemoryCatalogLibrary
from custom_components.vestahome.domain.graphic_catalog import parse_catalog
from custom_components.vestahome.domain.message import LogicalMessage

ROOT = Path(__file__).resolve().parents[1]
CANDLE = "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"


def message(color):
    bits = [list(row) for row in LogicalMessage.blank().bits]
    bits[0][0] = color
    return LogicalMessage(bits)


class CatalogCategoryVectorTests(unittest.TestCase):
    def test_declared_python_cases_preserve_original_and_complete_user_boards(self):
        fixture = json.loads(
            (ROOT / "contracts/spec/test-vectors/library-catalog-categories-v1.json").read_text()
        )
        self.assertEqual(fixture["schemaVersion"], 1)
        cases = [case for case in fixture["cases"] if "python" in case["consumers"]]
        self.assertEqual(len(cases), 4)
        self.assertEqual(len({case["id"] for case in cases}), 4)
        for case in cases:
            with self.subTest(case=case["id"]):
                catalog = parse_catalog(
                    (ROOT / "contracts/spec/graphic-catalog-v1.json").read_text()
                )
                identities = iter(UUID(int=value) for value in range(1, 100))
                library = MemoryCatalogLibrary(
                    catalog,
                    new_id=identities.__next__,
                    now=lambda: datetime(2026, 1, 1, tzinfo=UTC),
                )
                if "orderedNames" in case:
                    self.check_custom_slot(library, catalog, case)
                elif "disposition" in case:
                    self.check_mixed_removal(library, catalog, case)
                elif case["id"] == "recreate-category-after-name-reuse":
                    self.check_reused_category(library, catalog, case)
                else:
                    self.fail("Unknown shared category case")

    def restore_original(self, library):
        state = library.overlay(CANDLE)
        library.restore_original(CANDLE, state.revision, library.generation)

    def check_custom_slot(self, library, catalog, case):
        category = catalog.asset(CANDLE).category_id
        identities = {item.name: item.id for item in library.graphics(category)}
        library.reorder_items(
            category, [identities[name] for name in case["orderedNames"]], library.generation
        )
        self.assertEqual([item.name for item in library.graphics(category)], case["orderedNames"])
        replacement, _ = library.replace_original(library.review_original(CANDLE), message("Blue"))
        self.assertEqual([item.name for item in library.graphics(category)], case["orderedNames"])
        self.restore_original(library)
        self.assertCountEqual(
            [item.name for item in library.graphics(category)],
            [*case["orderedNames"], "Candle - revised"],
        )
        self.assertEqual(library.get(replacement.id).message, message("Blue"))
        self.assertFalse(library.get(replacement.id).trashed)
        self.assertEqual(library.get(replacement.id).name, "Candle - revised")

    def check_mixed_removal(self, library, catalog, case):
        category_id = catalog.asset(CANDLE).category_id
        category = next(value for value in library.categories() if value.id == category_id)
        library.replace_original(library.review_original(CANDLE), message("Blue"))
        library.create("User", category_id, message("Red"))
        prior = library.create("Prior", category_id, message("White"))
        library.delete(prior.id, prior.revision)
        retained = {item.id: item for item in (*library.items(), *library.items(trashed=True))}
        generation = library.generation
        library.delete_category(
            category.id, category.revision, generation, disposition=case["disposition"]
        )
        self.assertEqual(library.generation, generation + 1)
        self.assertEqual(sorted(item.name for item in library.items()), sorted(case["activeNames"]))
        self.assertEqual(
            sorted(item.name for item in library.items(trashed=True)), sorted(case["deletedNames"])
        )
        self.restore_original(library)
        assigned = library.overlay(CANDLE).category_id or catalog.asset(CANDLE).category_id
        restored_category = next(value for value in library.categories() if value.id == assigned)
        self.assertEqual(restored_category.name, case["expectedOriginalCategory"])
        self.assertIn(CANDLE, [value.id for value in library.graphics(assigned)])
        for identity, original in retained.items():
            recovered = library.get(identity)
            self.assertEqual(
                (recovered.message, recovered.captured_utc, recovered.order),
                (original.message, original.captured_utc, original.order),
            )
        self.assertEqual(len(library.items()) + len(library.items(trashed=True)), len(retained))

    def check_reused_category(self, library, catalog, case):
        category = library.add_category(case["categoryName"])
        state = library.overlay(CANDLE)
        library.move_original(CANDLE, state.revision, library.generation, category.id)
        library.delete_category(
            category.id, category.revision, library.generation, disposition="delete"
        )
        unrelated = library.add_category(case["categoryName"])
        self.restore_original(library)
        restored = next(value for value in library.categories() if value.id == category.id)
        self.assertEqual(restored.name, case["restoredCategoryName"])
        self.assertNotEqual(restored.id, unrelated.id)
        self.assertEqual(library.graphics(unrelated.id), ())
        self.assertEqual(library.graphics(restored.id)[0].message, catalog.asset(CANDLE).message)
