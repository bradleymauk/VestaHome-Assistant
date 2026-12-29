"""Native target room projection uses disposable registry values only."""

import unittest
from types import SimpleNamespace

from custom_components.vestahome.connected_target_presentation import capture, display_name
from custom_components.vestahome.const import CONF_PLAYGROUND
from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
from custom_components.vestahome.domain.library import LibraryError
from tests.test_board_management import native_fixture


class TargetPresentationTests(unittest.TestCase):
    def test_native_aliases_use_exact_device_identity_and_portable_name_bound(self):
        native, entries, devices = native_fixture()
        entry = entries.entry
        devices.device.name_by_user = "  Front hall  "
        devices.note_device = SimpleNamespace(id="note", area_id=None, name_by_user="Desk Note")
        physical = capture(native)
        self.assertEqual(display_name(physical, entry.entry_id, entry.title), "Front hall")
        self.assertNotIn(NOTE_HISTORY_TARGET, physical)
        for name in ("😀" * 51, "Bad\x00name", "\ud800", "   "):
            with self.subTest(name=repr(name)):
                devices.device.name_by_user = name
                projected = capture(native)
                self.assertEqual(display_name(projected, entry.entry_id, entry.title), entry.title)
        entry.data = {CONF_PLAYGROUND: True}
        virtual = capture(native)
        self.assertEqual(display_name(virtual, NOTE_HISTORY_TARGET, "Note"), "Desk Note")
        self.assertEqual(native.capture()[0].name, entry.title)
        devices.device.name_by_user = "Kitchen"
        virtual = capture(native)
        self.assertEqual(display_name(virtual, entry.entry_id, "Primary"), "Kitchen")
        self.assertEqual(display_name(virtual, NOTE_HISTORY_TARGET, "Note"), "Desk Note")
        self.assertEqual(devices.writes, [])
        self.assertEqual(entries.writes, [])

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
        self.assertEqual(
            capture(native, appearance_for={"virtual": "White"}.get)["virtual"],
            ("playground", "", None, "White"),
        )

    def test_both_siblings_share_area_admission_and_icon_validation(self):
        native, entries, devices = native_fixture()
        entries.entry.data = {CONF_PLAYGROUND: True}
        devices.note_device = SimpleNamespace(id="note", area_id=None, name_by_user="Desk Note")
        for device, key in (
            (devices.device, entries.entry.entry_id),
            (devices.note_device, NOTE_HISTORY_TARGET),
        ):
            with self.subTest(key=key):
                device.area_id = None
                self.assertEqual(capture(native)[key][1:3], ("", None))
                device.area_id = "area-a"
                self.assertEqual(capture(native, {"area-a": "mdi:desk"})[key][2], "mdi:desk")
                for invalid in ("", "a\n", "x" * 129, 7):
                    self.assertIsNone(capture(native, {"area-a": invalid})[key][2])
                device.area_id = "missing"
                with self.assertRaisesRegex(LibraryError, "shared_board_registry_changed"):
                    capture(native)
                device.area_id = None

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
