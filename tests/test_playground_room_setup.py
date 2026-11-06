"""First-room completion is distinct from nullable assignment; all stores fake."""

import asyncio
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from custom_components.vestahome.board_settings_host import DATA_KEY, ERRORS
from custom_components.vestahome.const import CONF_PLAYGROUND
from custom_components.vestahome.domain.board_settings import BoardSettingsError, parse_request
from custom_components.vestahome.playground_room_setup import COMPLETE, assign, read
from tests import test_board_management as management_tests
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_schedule_authority import production_body


class PlaygroundRoomSetupTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        await management_tests.ManagementTests.asyncSetUp(self)
        self.entries.entry.data = {CONF_PLAYGROUND: True}
        self.entries.entry.title = "Playground"
        self.entries.entry.options = {COMPLETE: False}

    async def setup_read(self):
        return await self.owner.run_management(
            lambda: read(self.native.hass, self.manager, lambda: None)
        )

    async def choose(self, value, snapshot=None):
        snapshot = snapshot or await self.setup_read()
        return await self.owner.run_management(
            lambda: assign(
                self.native.hass,
                self.manager,
                {"entry_id": snapshot["entry_id"], "review": snapshot["review"], "area_id": value},
                lambda: None,
            )
        )

    async def test_new_virtual_entry_requires_choice_without_a_default_room(self):
        value = await self.setup_read()
        self.assertTrue(value["required"])
        self.assertIsNone(value["settings"]["boards"][0]["area_id"])
        self.assertEqual(self.devices.writes, [])
        self.assertEqual(self.entries.writes, [])
        self.assertEqual(self.journal.writes, 0)

    async def test_no_room_completes_setup_and_does_not_prompt_again(self):
        value = await self.choose(None)
        self.assertFalse(value["required"])
        self.assertTrue(self.entries.entry.options[COMPLETE])
        self.assertIsNone(self.devices.device.area_id)
        self.assertEqual(self.devices.writes, [])
        self.assertTrue(self.journal.value.completed)
        self.assertFalse((await self.setup_read())["required"])

    async def test_selected_room_is_assigned_before_completion_is_recorded(self):
        update = self.entries.async_update_entry

        def completed(entry, **fields):
            if fields.get("options", {}).get(COMPLETE):
                self.assertEqual(self.devices.device.area_id, "area-b")
                self.assertTrue(self.journal.value.completed)
            update(entry, **fields)

        self.entries.async_update_entry = completed
        self.assertFalse((await self.choose("area-b"))["required"])
        self.assertEqual(self.devices.writes, [{"area_id": "area-b"}])

    async def test_existing_installations_preserve_unassigned_and_assigned_choices(self):
        for area in (None, "area-a"):
            self.entries.entry.options = {}
            self.devices.device.area_id = area
            self.assertFalse((await self.setup_read())["required"])
            self.assertEqual(self.devices.device.area_id, area)
        self.assertEqual(self.entries.writes, [])
        self.assertEqual(self.devices.writes, [])

    async def test_physical_entries_are_never_sent_to_the_virtual_room_popup(self):
        self.entries.entry.data = {CONF_PLAYGROUND: False}
        self.assertFalse((await self.setup_read())["required"])
        self.assertEqual(self.entries.writes, [])

    async def test_external_room_edit_retires_the_popup_review(self):
        before = await self.setup_read()
        self.devices.device.area_id = "area-a"
        with self.assertRaises(BoardSettingsError):
            await self.choose("area-b", before)
        self.assertFalse(self.entries.entry.options[COMPLETE])
        self.assertEqual(self.devices.writes, [])

    async def test_failed_native_save_never_marks_setup_complete(self):
        def failed(*_args, **_kwargs):
            raise OSError("Synthetic registry failure")

        self.devices.async_update_device = failed
        with self.assertRaises(BoardSettingsError):
            await self.choose("area-a")
        self.assertFalse(self.entries.entry.options[COMPLETE])
        self.assertEqual(self.entries.writes, [])

    async def test_initial_room_choice_preserves_effective_white_appearance(self):
        self.entries.entry.options["setup_appearance"] = "White"
        await self.choose("area-a")
        self.assertEqual(dict(self.owner.state.profiles)[self.entries.entry.entry_id], "White")
        self.assertEqual(self.entries.entry.options["setup_appearance"], "White")

    async def test_normal_admin_endpoint_and_injected_fields_cannot_expand_the_scope(self):
        root = Path(__file__).parents[1] / "custom_components/vestahome"
        namespace = dict(
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            DATA_KEY=DATA_KEY,
            LEASE="lease",
            ERRORS=ERRORS,
            BoardSettingsError=BoardSettingsError,
            parse_request=parse_request,
            read=read,
            assign=assign,
        )
        old = root / "board_settings_websocket.py"
        namespace["_Lease"] = production_body(old, "_Lease", namespace)
        namespace["_error"] = production_body(old, "_error", namespace)
        body = production_body(
            root / "playground_room_setup_websocket.py",
            "websocket_playground_room_setup",
            namespace,
        )
        replies = []
        client = SimpleNamespace(
            user=SimpleNamespace(id="synthetic_admin", is_admin=True),
            subscriptions={},
            send_result=lambda _number, value: replies.append(value),
            send_error=lambda _number, code, _message: replies.append(code),
        )
        self.native.hass.data = {DATA_KEY: self.owner}
        command = {"id": 1, "type": "vestahome/playground_room_setup", "action": "read"}
        await body(self.native.hass, client, command)
        value = replies.pop()
        self.assertTrue(value["required"])
        await body(self.native.hass, client, command | {"actor": "forged"})
        self.assertEqual(replies.pop(), "invalid_board_settings")
        client.user.is_admin = False
        await body(self.native.hass, client, command)
        self.assertEqual(replies.pop(), "unauthorized")
        client.user.is_admin = True
        request = {"entry_id": value["entry_id"], "review": value["review"], "area_id": None}
        await body(
            self.native.hass,
            client,
            command | {"action": "assign", "settings": json.dumps(request)},
        )
        self.assertFalse(replies.pop()["required"])
        self.assertEqual(client.subscriptions, {})
        self.assertEqual(self.devices.writes, [])
