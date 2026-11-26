"""Independent consumer of the shared Library name vectors."""

import json
import unittest
from pathlib import Path

from custom_components.vestahome.domain.library_names import (
    LibraryNameError,
    comparison_key,
    normalize_name,
    restored_name,
    trim_name,
)

ROOT = Path(__file__).resolve().parents[1]


class LibraryNameTests(unittest.TestCase):
    def test_translation_matches_every_frozen_mapping_and_unmapped_scalar(self):
        from custom_components.vestahome.domain._library_names import ORDINAL_UPPER

        for code in (*ORDINAL_UPPER, 0x1F642, 0x10FFFF, 0x00DF):
            source = "x" + chr(code) + "y"
            name = normalize_name(source)
            expected = "".join(chr(ORDINAL_UPPER.get(ord(char), ord(char))) for char in name)
            self.assertEqual(comparison_key(source), expected)

    def test_shared_normalization_comparisons_and_utf16_bounds(self):
        vectors = json.loads(
            (ROOT / "contracts/spec/test-vectors/library-naming-v1.json").read_text(
                encoding="utf-8"
            )
        )
        for case in vectors["normalization"]:
            with self.subTest(case=case["id"]):
                self.assertEqual(trim_name(case["input"]), case["normalized"])
                if case["valid"]:
                    self.assertEqual(normalize_name(case["input"]), case["normalized"])
                    self.assertEqual(comparison_key(case["input"]), case["comparisonKey"])
                else:
                    with self.assertRaises(LibraryNameError):
                        normalize_name(case["input"])
        for case in vectors["comparisons"]:
            with self.subTest(case=case["id"]):
                self.assertEqual(
                    comparison_key(case["left"]) == comparison_key(case["right"]), case["equal"]
                )

    def test_invalid_inputs_and_surrogates_have_safe_errors(self):
        for value in (None, 1, True, [], "", "\ud800", "\udc00", "private" * 80):
            with self.assertRaisesRegex(LibraryNameError, "^invalid_library_name$"):
                normalize_name(value)

    def test_shared_recovery_names_through_the_domain_restore_path(self):
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
        from custom_components.vestahome.domain.library import MemoryLibrary
        from custom_components.vestahome.domain.message import LogicalMessage

        vectors = json.loads(
            (ROOT / "contracts/spec/test-vectors/library-recovery-v1.json").read_text(
                encoding="utf-8"
            )
        )

        def expand(parts):
            return "".join(text * count for text, count in parts)

        for case in vectors["cases"]:
            with self.subTest(case=case["id"]):
                library = MemoryLibrary()
                category = library.add_category("Original category")
                item = library.create(expand(case["name"]), category.id, LogicalMessage.blank())
                deleted = library.delete(item.id, item.revision)
                occupied = tuple(
                    library.create(expand(parts), SAVED_CATEGORY_ID, LogicalMessage.blank())
                    for parts in case["occupied"]
                )
                restored = library.restore(item.id, deleted.revision)
                self.assertEqual(restored.name, expand(case["expected"]))
                self.assertEqual(restored.id, item.id)
                self.assertEqual(restored.category_id, item.category_id)
                self.assertEqual(restored.message, item.message)
                self.assertEqual(normalize_name(restored.name), restored.name)
                for original in occupied:
                    self.assertEqual(library.get(original.id), original)

    def test_recovery_suffixes_preserve_unicode_and_do_not_overwrite(self):
        occupied = {comparison_key(name) for name in ("Candle", "Candle (restored 1)")}
        self.assertEqual(restored_name("Candle", occupied), "Candle (restored 2)")
        for name in ("A" * 80, "😀" * 40):
            recovered = restored_name(name, {comparison_key(name)})
            self.assertLessEqual(len(recovered.encode("utf-16-le")) // 2, 80)
            self.assertTrue(recovered.endswith(" (restored 1)"))
            self.assertEqual(normalize_name(recovered), recovered)
