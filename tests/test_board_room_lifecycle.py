"""Real native room mutation owner over disposable registry metadata."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

from custom_components.vestahome.const import CONF_PLAYGROUND
from custom_components.vestahome.domain.board_settings import BoardSettingsError
from tests.test_board_management import native_fixture


class BoardRoomLifecycleTests(unittest.TestCase):
    def fixture(self, virtual):
        native, entries, devices = native_fixture()
        if virtual:
            entries.entry.data = {CONF_PLAYGROUND: True}
            entries.entry.title = "Playground"
        return native, entries, devices

    def test_physical_and_virtual_devices_can_assign_move_and_clear_their_room(self):
        for virtual in (False, True):
            with self.subTest(virtual=virtual):
                native, entries, devices = self.fixture(virtual)
                identity = devices.device.id
                for room in ("area-a", "area-b", None):
                    before = native.capture()[0]
                    native.apply(before, replace(before, area_id=room))
                    current = native.capture()[0]
                    self.assertEqual(current.area_id, room)
                    self.assertEqual(current.device_id, identity)
                    self.assertEqual(current.virtual, virtual)
                self.assertEqual(
                    devices.writes,
                    [{"area_id": "area-a"}, {"area_id": "area-b"}, {"area_id": None}],
                )
                self.assertEqual(entries.writes, [])
                self.assertEqual(entries.reloads, [])

    def test_room_rename_preserves_native_id_and_repeated_assignment_does_not_write(self):
        native, entries, devices = self.fixture(True)
        before = native.capture()[0]
        native.apply(before, replace(before, area_id="area-a"))
        native.area_registry.async_get_area("area-a").name = "Renamed room"
        current = native.capture()[0]
        native.apply(current, current)
        self.assertEqual(native.capture()[0].area_id, "area-a")
        self.assertEqual(len(devices.writes), 1)
        self.assertEqual(entries.writes, [])

    def test_deleted_room_is_revalidated_before_mutation_for_both_board_kinds(self):
        for virtual in (False, True):
            with self.subTest(virtual=virtual):
                native, entries, devices = self.fixture(virtual)
                before = native.capture()[0]
                proposed = replace(before, area_id="area-a")
                native.area_registry.async_get_area = lambda _key: None
                with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
                    native.apply(before, proposed)
                self.assertEqual(devices.writes, [])
                self.assertEqual(entries.writes, [])

    def test_external_room_edit_invalidates_an_old_proposal(self):
        native, entries, devices = self.fixture(True)
        before = native.capture()[0]
        devices.device.area_id = "area-b"
        with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
            native.apply(before, replace(before, area_id="area-a"))
        self.assertEqual(native.capture()[0].area_id, "area-b")
        self.assertEqual(devices.writes, [])
        self.assertEqual(entries.writes, [])

    def test_replaced_device_cannot_receive_an_old_room_proposal(self):
        native, entries, devices = self.fixture(False)
        before = native.capture()[0]
        devices.device = SimpleNamespace(id="replacement-device", area_id=None)
        with self.assertRaisesRegex(BoardSettingsError, "board_settings_changed"):
            native.apply(before, replace(before, area_id="area-a"))
        self.assertEqual(devices.writes, [])
        self.assertEqual(entries.writes, [])
