"""Revised replacement names are bounded and independent of the device/network."""

import unittest

from custom_components.vestahome.domain.library_names import comparison_key, revised_name


class RevisedNameTests(unittest.TestCase):
    def test_sequence_uses_first_available_case_insensitive_active_name(self):
        occupied = {comparison_key(value) for value in ("CANDLE - REVISED", "Candle - revised 3")}
        self.assertEqual(
            revised_name("Candle", lambda key: key in occupied, len(occupied)), "Candle - revised 2"
        )
        self.assertEqual(revised_name("Candle", lambda _key: False, 0), "Candle - revised")

    def test_suffix_never_splits_supplementary_scalars_or_exceeds_name_budget(self):
        name = "😀" * 40
        result = revised_name(name, lambda _key: False, 0)
        self.assertEqual(result, "😀" * 35 + " - revised")
        self.assertEqual(len(result.encode("utf-16-le")) // 2, 80)
