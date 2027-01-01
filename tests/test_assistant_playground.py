"""Virtual identity and paired naming never mutate local Current or hardware profiles."""

import ast
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID

from custom_components.vestahome.board_native import register_playground_device
from custom_components.vestahome.board_settings_host import DATA_KEY as BOARD_SETTINGS_KEY
from custom_components.vestahome.board_settings_host import board_visible
from custom_components.vestahome.const import CONF_PLAYGROUND, CONF_PRODUCT
from custom_components.vestahome.domain.assistant_playground import (
    assistant_playground_identity,
)
from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_management_host import STATE_KEY
from custom_components.vestahome.library_host import DATA_KEY as LIBRARY_KEY
from custom_components.vestahome.playground_presentation import (
    assistant_playground_target,
    board_display_name,
    sync_entry_device_name,
)
from custom_components.vestahome.workspace_status import workspace_status
from tests.test_animation_player import SocketFreeTestLoop


class PlaygroundProvisioningTests(unittest.TestCase):
    def test_both_virtual_devices_use_one_config_entry_and_service_registration(self):
        registry = Mock()
        registry_api = SimpleNamespace(
            async_get=lambda _hass: registry,
            DeviceEntryType=SimpleNamespace(SERVICE="service"),
        )
        entry = SimpleNamespace(
            entry_id="playground-entry", title="Playground", data={CONF_PLAYGROUND: True}
        )
        with patch.dict(
            sys.modules, {"homeassistant.helpers": SimpleNamespace(device_registry=registry_api)}
        ):
            register_playground_device(object(), entry)
        self.assertEqual(registry.async_get_or_create.call_count, 2)
        flagship, note = (call.kwargs for call in registry.async_get_or_create.call_args_list)
        self.assertEqual(flagship["identifiers"], {("vestahome", entry.entry_id)})
        self.assertEqual(note["identifiers"], {("vestahome", NOTE_HISTORY_TARGET)})
        self.assertEqual(flagship["name"], "Playground Assistant")
        self.assertEqual(note["name"], "Playground Assistant Note")
        for row in (flagship, note):
            self.assertEqual(row["config_entry_id"], entry.entry_id)
            self.assertEqual(row["entry_type"], "service")


def fixture():
    virtual = SimpleNamespace(
        entry_id="native-playground",
        data={CONF_PLAYGROUND: True},
        title="Playground",
        options={},
    )
    physical = SimpleNamespace(entry_id="physical", data={}, title="Kitchen")
    snapshot = dict(computers={"computer": dict(approved=True)}, restore_pending=False)
    lease = SimpleNamespace(
        identity=SimpleNamespace(coordinator="installation_a", history="history_a"),
        check=lambda: None,
    )
    manager = SimpleNamespace(
        closed=False,
        computers=SimpleNamespace(snapshot=snapshot),
        owner=object(),
        host=SimpleNamespace(coordinator=SimpleNamespace(capture_read=lambda owner: lease)),
    )
    entries = [virtual, physical]
    hass = SimpleNamespace(
        data={STATE_KEY: manager},
        config_entries=SimpleNamespace(async_entries=lambda domain: entries),
    )
    coordinator = SimpleNamespace(virtual=True, closed=False)
    return hass, virtual, physical, manager, lease, entries, coordinator


class NativeNameTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_title_and_alias_edits_preserve_both_identities_and_native_assignments(self):
        hass, virtual, physical, *_, coordinator = fixture()
        devices = {
            target: SimpleNamespace(id=target, name=name, name_by_user=None, area_id=area)
            for target, name, area in (
                (virtual.entry_id, "Playground Assistant", "office"),
                (NOTE_HISTORY_TARGET, "Playground Assistant Note", "desk"),
                (physical.entry_id, "Kitchen", "kitchen"),
            )
        }
        registry = Mock()
        registry.async_get_device_by_identifier.side_effect = lambda key, _: devices[key[1]]

        def update(target, **fields):
            vars(devices[target]).update(fields)

        registry.async_update_device.side_effect = update
        hass.data[BOARD_SETTINGS_KEY] = SimpleNamespace(
            management=SimpleNamespace(native=SimpleNamespace(devices=registry))
        )
        hass.config_entries.async_get_entry = {
            entry.entry_id: entry for entry in (virtual, physical)
        }.get
        helper = SimpleNamespace(device_registry=SimpleNamespace(async_get=lambda _: registry))

        def resolve(_):
            return virtual, coordinator

        original = assistant_playground_target(hass, resolve)
        with patch.dict(sys.modules, {"homeassistant.helpers": helper}):
            for entry in (physical, virtual):
                primary = devices[entry.entry_id]
                area = primary.area_id
                primary.name_by_user = "Custom"
                entry.title = "Renamed service"
                await sync_entry_device_name(hass, entry)
                self.assertEqual(primary.name, "Renamed service")
                self.assertEqual(primary.area_id, area)
                self.assertEqual(board_display_name(hass, entry), "Custom")
                primary.name_by_user = None
                self.assertEqual(board_display_name(hass, entry), "Renamed service")
                await sync_entry_device_name(hass, entry)
            self.assertEqual(registry.async_update_device.call_count, 2)
        devices[NOTE_HISTORY_TARGET].name_by_user = "Small"
        self.assertEqual(board_display_name(hass, virtual, note=True), "Small")
        self.assertEqual(devices[NOTE_HISTORY_TARGET].area_id, "desk")
        renamed = assistant_playground_target(hass, resolve)
        self.assertEqual(renamed.name, "Renamed service")
        self.assertEqual(renamed, original)


class AssistantPlaygroundTests(unittest.TestCase):
    def test_identity_is_nonempty_stable_and_installation_scoped(self):
        value = assistant_playground_identity("installation_a")
        self.assertEqual(str(UUID(value)), value)
        self.assertTrue(UUID(value).int)
        self.assertEqual(UUID(value).version, 5)
        self.assertEqual(value, "9ac45dc5-e1cc-5cd5-af8d-519beb3229d4")
        self.assertEqual(value, assistant_playground_identity("installation_a"))
        self.assertNotEqual(value, assistant_playground_identity("installation_b"))

    def test_invalid_installation_identity_is_not_normalized_or_randomized(self):
        for value in (None, 1, "", " ", "invalid/address", "a" * 129):
            with self.subTest(value=value), self.assertRaises(SharedSettingsError):
                assistant_playground_identity(value)

    def test_virtual_presentation_is_consistent_before_and_after_approval(self):
        hass, virtual, physical, manager, *_ = fixture()
        self.assertEqual(board_display_name(hass, virtual), "Playground Assistant")
        self.assertEqual(board_display_name(hass, physical), "Kitchen")
        self.assertEqual(virtual.title, "Playground")
        self.assertEqual(virtual.data, {CONF_PLAYGROUND: True})
        physical.title = "Playground"
        self.assertEqual(board_display_name(hass, physical), "Playground")
        manager.computers.snapshot["computers"]["computer"]["approved"] = False
        self.assertEqual(board_display_name(hass, virtual), "Playground Assistant")

    def test_waiting_request_and_autoapproval_setting_do_not_establish_pairing(self):
        hass, virtual, _, manager, *_ = fixture()
        for snapshot in (None, dict(computers={}, auto_approve=True)):
            manager.computers.snapshot = snapshot
            self.assertEqual(board_display_name(hass, virtual), "Playground Assistant")
            self.assertIsNone(assistant_playground_target(hass, lambda native: None))
        manager.computers = None
        self.assertEqual(board_display_name(hass, virtual), "Playground Assistant")
        hass.data.clear()
        self.assertEqual(board_display_name(hass, virtual), "Playground Assistant")

    def test_paired_name_survives_execution_hold_without_granting_a_target(self):
        hass, virtual, _, manager, _, _, coordinator = fixture()
        manager.computers.snapshot["restore_pending"] = True
        self.assertEqual(board_display_name(hass, virtual), "Playground Assistant")

        self.assertIsNone(assistant_playground_target(hass, lambda native: (virtual, coordinator)))

    def test_closing_manager_retires_target_and_does_not_change_native_title(self):
        hass, virtual, _, manager, *_ = fixture()
        manager.closed = True
        self.assertIsNone(assistant_playground_target(hass, lambda native: None))
        self.assertEqual(virtual.title, "Playground")

    def test_one_native_virtual_entry_maps_to_stable_descriptor_across_reconnect(self):
        hass, virtual, _, manager, lease, entries, coordinator = fixture()

        def resolve(native):
            return virtual, coordinator

        before = assistant_playground_target(hass, resolve)
        self.assertEqual(before.name, "Playground Assistant")
        self.assertEqual(before.native, virtual.entry_id)
        self.assertEqual(before.special_bit, "Heart")
        self.assertEqual(before.identity, assistant_playground_identity("installation_a"))
        lease.identity.history = "replacement_history"
        manager.computers.snapshot["computers"]["another_computer"] = dict(approved=True)
        virtual.entry_id = "recreated_native_entry"
        virtual.options["special_bit"] = "Degree"
        after = assistant_playground_target(hass, resolve)
        self.assertEqual(after.identity, before.identity)
        self.assertEqual(after.native, "recreated_native_entry")
        self.assertEqual(after.special_bit, "Degree")
        self.assertEqual(len(entries), 2)

    def test_absent_ambiguous_or_unloaded_virtual_entry_never_guesses_a_target(self):
        hass, virtual, physical, _, _, entries, coordinator = fixture()

        def resolve(native):
            return virtual, coordinator

        entries.append(SimpleNamespace(data={CONF_PLAYGROUND: True}))
        self.assertIsNone(assistant_playground_target(hass, resolve))
        entries.pop()
        for resolution in (None, (physical, coordinator)):
            self.assertIsNone(
                assistant_playground_target(hass, lambda native, resolution=resolution: resolution)
            )
        coordinator.closed = True
        self.assertIsNone(assistant_playground_target(hass, resolve))
        coordinator.closed = False
        coordinator.virtual = False
        self.assertIsNone(assistant_playground_target(hass, resolve))
        entries.remove(virtual)
        self.assertIsNone(assistant_playground_target(hass, resolve))

    def test_retired_installation_proof_and_invalid_bit_do_not_admit_descriptor(self):
        hass, virtual, _, _, lease, _, coordinator = fixture()

        def resolve(native):
            return virtual, coordinator

        def retired():
            raise ApprovalError()

        lease.check = retired
        self.assertIsNone(assistant_playground_target(hass, resolve))
        lease.check = lambda: None
        virtual.options["special_bit"] = "unknown"
        self.assertIsNone(assistant_playground_target(hass, resolve))

    def test_capabilities_adapter_renames_without_advertising_connected_virtual_support(self):
        from custom_components.vestahome.frontend_targets import workspace_routes

        hass, virtual, physical, *_ = fixture()
        path = Path(__file__).parents[1] / "custom_components/vestahome/websocket.py"
        function = next(
            node
            for node in ast.parse(path.read_text(encoding="utf-8")).body
            if isinstance(node, ast.FunctionDef) and node.name == "websocket_capabilities"
        )
        function.decorator_list = []
        function.body = [node for node in function.body if not isinstance(node, ast.ImportFrom)]
        namespace = dict(
            DOMAIN="vestahome",
            SETTINGS_KEY="absent-settings",
            LIBRARY_KEY=LIBRARY_KEY,
            workspace_routes=workspace_routes,
            shared_execution_required=lambda _owner: False,
            board_visible=board_visible,
            board_display_name=board_display_name,
            _loaded_board=lambda owner, native: (virtual, object()),
            CONF_PLAYGROUND=CONF_PLAYGROUND,
            CONF_PRODUCT=CONF_PRODUCT,
            workspace_metadata=lambda: {},
            workspace_status=workspace_status,
        )
        exec(compile(ast.Module(body=[function], type_ignores=[]), "adapter", "exec"), namespace)
        replies = []
        connection = SimpleNamespace(send_result=lambda identity, value: replies.append(value))
        namespace["websocket_capabilities"](hass, connection, {"id": 1})
        self.assertEqual(replies[0]["setup_status"], "ready")
        self.assertEqual(
            [(row["entry_id"], row["name"]) for row in replies[0]["boards"]],
            [(virtual.entry_id, "Playground Assistant"), (physical.entry_id, "Kitchen")],
        )
        self.assertEqual([row["product"] for row in replies[0]["boards"]], ["Flagship", "Flagship"])
        self.assertTrue(replies[0]["boards"][0]["virtual"])
        self.assertNotIn("room_setup_required", replies[0]["boards"][0])
        self.assertNotIn("shared_board", replies[0]["boards"][0])
        self.assertNotIn("virtual", replies[0]["boards"][1])
        self.assertEqual(replies[0]["boards"][1]["publication_mode"], "direct")
        self.assertNotIn("publication_mode", replies[0]["boards"][0])

        physical.data = {CONF_PRODUCT: "Note"}
        physical.state = SimpleNamespace(value="setup_retry")
        hass.config_entries.async_entries = lambda domain: [physical]
        namespace["_loaded_board"] = lambda _hass, _native: None
        namespace["websocket_capabilities"](hass, connection, {"id": 2})
        self.assertEqual(replies[-1]["setup_status"], "setup_retry")
        self.assertEqual(replies[-1]["boards"], [])

        namespace["_loaded_board"] = lambda _hass, _native: (
            physical,
            SimpleNamespace(product="Note"),
        )
        namespace["websocket_capabilities"](hass, connection, {"id": 3})
        self.assertEqual(replies[-1]["setup_status"], "ready")
        self.assertEqual(replies[-1]["boards"][0]["product"], "Note")
        self.assertEqual(replies[-1]["boards"][0]["entry_id"], physical.entry_id)
