"""Frontend vocabulary derives from the existing public logical glyph parser."""

import unittest

from custom_components.vestahome.domain.formatting import parse_text_character
from custom_components.vestahome.domain.presentation import typing_metadata
from custom_components.vestahome.domain.values import LOGICAL_VALUES


class PresentationTests(unittest.TestCase):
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
