"""Production adapter body with synthetic auth/config boundaries, no HA host."""

import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from custom_components.vestahome.board_settings_host import (
    DATA_KEY,
    ERRORS,
    BoardSettingsHost,
    settings_snapshot,
)
from custom_components.vestahome.domain.board_settings import BoardSettingsError, parse_request
from custom_components.vestahome.note_playground import (
    STORAGE_KEY,
    VISIBILITY_SIGNAL,
    NotePlayground,
)
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_board_settings import MemoryStore, draft
from tests.test_note_playground import MemoryStore as NoteStore
from tests.test_schedule_authority import production_body


class AuthorityTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.store = MemoryStore()

        async def execute(call):
            return call()

        self.owner = BoardSettingsHost(self.store, execute)
        await self.owner.read()
        self.boards = [
            {"entry_id": "board-a", "name": "Synthetic", "virtual": False, "available": True}
        ]
        self.hass = SimpleNamespace(data={DATA_KEY: self.owner})
        self.replies = []
        self.client = SimpleNamespace(
            user=SimpleNamespace(is_admin=True),
            subscriptions={},
            send_result=lambda *args: self.replies.append(("result", args)),
            send_error=lambda *args: self.replies.append(("error", args)),
        )
        path = Path(__file__).parents[1] / "custom_components/vestahome/board_settings_websocket.py"
        namespace = dict(
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            DATA_KEY=DATA_KEY,
            ERRORS=ERRORS,
            LEASE="lease",
            BoardSettingsError=BoardSettingsError,
            parse_request=parse_request,
            settings_snapshot=settings_snapshot,
            configured_boards=lambda _: self.boards,
        )
        namespace["_Lease"] = production_body(path, "_Lease", namespace)
        namespace["_error"] = production_body(path, "_error", namespace)
        self.adapter = production_body(path, "websocket_board_settings", namespace)

    def message(self):
        return {
            "id": 1,
            "type": "vestahome/board_settings",
            "action": "save",
            "settings": json.dumps(draft()),
        }

    async def test_note_settings_reuse_the_authority_lease(self):
        note = NotePlayground(NoteStore())
        self.hass.data[STORAGE_KEY] = note
        message = self.message() | {
            "product": "Note",
            "settings": {"revision": 0, "visible": False},
        }
        dispatch = Mock()
        with patch.dict(
            sys.modules,
            {"homeassistant.helpers.dispatcher": SimpleNamespace(async_dispatcher_send=dispatch)},
        ):
            await self.adapter(self.hass, self.client, message)
        dispatch.assert_called_once_with(self.hass, VISIBILITY_SIGNAL)
        self.assertEqual(self.replies[0][0], "result")
        self.assertFalse((await note.snapshot())["visible"])

        entered, release = asyncio.Event(), asyncio.Event()
        original = note.set_preferences

        async def gate(**kwargs):
            entered.set()
            await release.wait()
            return await original(**kwargs)

        note.set_preferences = gate
        task = asyncio.create_task(
            self.adapter(
                self.hass, self.client, message | {"settings": {"revision": 1, "visible": True}}
            )
        )
        async with asyncio.timeout(2):
            await entered.wait()
        self.client.user.is_admin = False
        release.set()
        await task
        self.assertEqual(self.replies[-1][1][1], "unauthorized")
        self.assertFalse((await note.snapshot())["visible"])

    async def test_virtual_note_settings_rejects_noncanonical_preference_types(self):
        note = NotePlayground(NoteStore())
        self.hass.data[STORAGE_KEY] = note
        for settings in ({"revision": True, "visible": False}, {"revision": 0, "visible": 0}):
            with self.subTest(settings=settings):
                await self.adapter(
                    self.hass,
                    self.client,
                    self.message() | {"product": "Note", "settings": settings},
                )
                self.assertEqual(self.replies[-1][1][1], "invalid_board_settings")
        self.assertTrue((await note.snapshot())["visible"])

    async def test_authority_and_membership_are_rechecked_before_dispatch(self):
        for mode in ("disconnect", "revoke", "user", "owner", "shutdown", "boards"):
            with self.subTest(mode=mode):
                await self.asyncSetUp()
                entered, release = asyncio.Event(), asyncio.Event()
                original = self.owner.save

                async def gate(*args, entered=entered, release=release, original=original):
                    entered.set()
                    await release.wait()
                    return await original(*args)

                self.owner.save = gate
                task = asyncio.create_task(self.adapter(self.hass, self.client, self.message()))
                async with asyncio.timeout(2):
                    await entered.wait()
                if mode == "disconnect":
                    self.client.subscriptions["lease"]()
                elif mode == "revoke":
                    self.client.user.is_admin = False
                elif mode == "user":
                    self.client.user = SimpleNamespace(is_admin=True)
                elif mode == "owner":
                    self.hass.data[DATA_KEY] = object()
                elif mode == "shutdown":
                    self.owner.closed = True
                else:
                    self.boards.append({**self.boards[0], "entry_id": "board-b"})
                release.set()
                await task
                self.assertEqual(self.store.writes, 0)
                self.assertNotIn("lease", self.client.subscriptions)
                self.assertEqual(len(self.replies), 0 if mode == "disconnect" else 1)

    async def test_disconnect_after_admission_can_commit_but_never_sends_private_reply(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(call):
            entered.set()
            await release.wait()
            return call()

        self.owner.execute = held
        task = asyncio.create_task(self.adapter(self.hass, self.client, self.message()))
        async with asyncio.timeout(2):
            await entered.wait()
        self.client.subscriptions["lease"]()
        release.set()
        await task
        self.assertEqual(self.store.writes, 1)
        self.assertEqual(self.replies, [])

    async def test_unknown_fields_and_duplicate_json_are_redacted_before_write(self):
        for message in (
            self.message() | {"api_key": "synthetic-secret"},
            self.message() | {"settings": '{"revision":"0","revision":"1"}'},
        ):
            await self.adapter(self.hass, self.client, message)
        self.assertEqual(self.store.writes, 0)
        self.assertNotIn("synthetic-secret", str(self.replies))
        self.assertTrue(all(kind == "error" for kind, _ in self.replies))
