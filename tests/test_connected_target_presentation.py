"""Native target room projection uses disposable registry values only."""

import unittest
from types import SimpleNamespace

from custom_components.vestahome.connected_target_presentation import capture
from custom_components.vestahome.domain.library import LibraryError


class TargetPresentationTests(unittest.TestCase):
    def test_actual_native_assignments_and_unassigned_virtual_room_are_distinct(self):
        native = SimpleNamespace(
            areas=lambda: [{"area_id": "office", "name": "Office"}],
            capture=lambda: [
                SimpleNamespace(entry_id="physical", virtual=False, area_id="office"),
                SimpleNamespace(entry_id="virtual", virtual=True, area_id=None),
            ],
        )
        self.assertEqual(
            capture(native, {"office": "mdi:sofa"}),
            {"physical": ("physical", "Office", "mdi:sofa"), "virtual": ("playground", "", None)},
        )

    def test_missing_assignment_and_invalid_names_fail_without_truncation(self):
        for label in (None, "", "  ", "x" * 257, "x\n", "\ud800"):
            native = SimpleNamespace(
                areas=lambda label=label: [{"area_id": "office", "name": label}],
                capture=lambda: [
                    SimpleNamespace(entry_id="virtual", virtual=True, area_id="office")
                ],
            )
            with self.subTest(label_type=type(label).__name__), self.assertRaises(LibraryError):
                capture(native)
        native.areas = lambda: []
        with self.assertRaises(LibraryError):
            capture(native)
