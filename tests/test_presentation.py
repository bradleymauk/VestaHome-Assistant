"""Frontend vocabulary derives from the existing public logical glyph parser."""

import unittest

from custom_components.vestahome.domain.formatting import parse_text_character
from custom_components.vestahome.domain.presentation import (
    review_metadata,
    typing_metadata,
    workspace_metadata,
)
from custom_components.vestahome.domain.values import LOGICAL_VALUES


class PresentationTests(unittest.TestCase):
    def test_library_naming_metadata_is_shared_by_workspace_and_review(self):
        self.assertNotIn("library_names", typing_metadata())
        self.assertEqual(review_metadata(), workspace_metadata())
        first, second = review_metadata(), review_metadata()
        first["library_names"]["trimCodePoints"].clear()
        self.assertEqual(len(second["library_names"]["trimCodePoints"]), 25)
        self.assertEqual(len(second["library_names"]["ordinalUpperPairs"]), 1448)
        self.assertEqual(second["library_names"]["maximumUtf16Units"], 80)

    def test_every_exposed_glyph_reuses_public_parser(self):
        metadata = typing_metadata()
        for char, value in metadata["glyphs"].items():
            self.assertEqual(value, parse_text_character(char))
            self.assertIn(value, LOGICAL_VALUES)
        self.assertEqual(metadata["display"]["Degree"], "°")
        self.assertEqual(metadata["display"]["A"], "A")
        self.assertNotIn("ß", metadata["glyphs"])
        self.assertNotIn("ı", metadata["glyphs"])
        self.assertNotIn("♥", metadata["glyphs"])

    def test_metadata_is_complete_logical_and_defensively_allocated(self):
        first, second = typing_metadata(), typing_metadata()
        first["glyphs"]["a"] = "Wrong"
        self.assertEqual(second["glyphs"]["a"], "A")
        self.assertEqual(second["logical_values"], sorted(LOGICAL_VALUES))
        self.assertEqual((second["rows"], second["columns"]), (6, 22))
        self.assertNotIn("native", str(second).lower())
        self.assertEqual(len(second["preview_order"]), 64)
        self.assertEqual(len(set(second["preview_order"])), 64)
        self.assertEqual(second["preview_order"][0], "A")
        self.assertEqual(second["preview_order"][-1], "Violet")
        first["preview_order"][0] = "Wrong"
        self.assertEqual(second["preview_order"][0], "A")
