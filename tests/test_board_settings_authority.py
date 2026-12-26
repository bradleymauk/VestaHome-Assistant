"""Production adapter body with synthetic auth/config boundaries, no HA host."""

import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_host import (
    DATA_KEY,
    ERRORS,
    BoardSettingsHost,
)
from custom_components.vestahome.domain.board_settings import (
    VIRTUAL_NOTE_STARTUP_ENTRY_ID,
    BoardSettingsError,
    parse_request,
)
from custom_components.vestahome.note_playground import (
    STORAGE_KEY,
    VISIBILITY_SIGNAL,
    NotePlayground,
)
from tests.test_board_management import native_fixture
from tests.test_board_settings import MemoryStore
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import MemoryStore as NoteStore
from tests.test_schedule_authority import production_body


class AuthorityTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def asyncSetUp(self):
        self.store = MemoryStore()

        async def execute(call):
            return call()

        self.owner = BoardSettingsHost(self.store)
        self.native, self.entries, _ = native_fixture()
        self.transaction = CombinedBoardSave(self.store, execute, self.native)
        self.hass = SimpleNamespace(data={DATA_KEY: self.owner})
        self.owner.management = BoardManagement(
            self.owner, self.transaction, self.native, hass=self.hass
        )
        await self.owner.read()
        self.replies = []
        self.client = SimpleNamespace(
            user=SimpleNamespace(is_admin=True),
            subscriptions={},
            send_result=lambda *args: self.replies.append(("result", args)),
            send_error=lambda *args: self.replies.append(("error", args)),
        )
        path = (
            Path(__file__).parents[1] / "custom_components/vestahome/board_management_websocket.py"
        )
        namespace = dict(
            __package__="custom_components.vestahome",
            asyncio=asyncio,
            DATA_KEY=DATA_KEY,
            ERRORS=ERRORS,
            LEASE="lease",
            BoardSettingsError=BoardSettingsError,
            parse_request=parse_request,
        )
        namespace["_Lease"] = production_body(path, "_Lease", namespace)
        namespace["_error"] = production_body(path, "_error", namespace)
        self.management_adapter = production_body(path, "websocket_board_management", namespace)

    async def virtual_message(self, revision, **changes):
        workspace = await self.owner.management.snapshot(lambda: None)
        return {
            "id": 1,
            "type": "vestahome/board_management",
            "action": "save_target",
            "settings": json.dumps(
                {
                    "entry_id": VIRTUAL_NOTE_STARTUP_ENTRY_ID,
                    "revision": workspace["revision"],
                    "baseline": workspace["baseline"],
                    "target_revision": revision,
                    **changes,
                }
            ),
        }

    def attach_virtual_note(self):
        note = NotePlayground(NoteStore())
        self.hass.data[STORAGE_KEY] = note
        return note

    async def message(self):
        reviewed = await self.owner.management.snapshot(lambda: None)
        return {
            "id": 1,
            "type": "vestahome/board_management",
            "action": "set_startup",
            "settings": json.dumps(
                {
                    "baseline": reviewed["baseline"],
                    "revision": reviewed["revision"],
                    "preferred_entry_id": "board-a",
                }
            ),
        }

    async def test_startup_receipt_includes_note_before_a_peer_can_take_the_lease(self):
        note = self.attach_virtual_note()
        self.entries.entry.data = {"playground": True}
        self.owner.note_startup_revision = lambda: note.startup_visibility_revision

        async def verify(admission):
            await note.settings_snapshot()
            return note.startup_visibility_revision, admission

        self.owner.management.verify_note_startup = verify
        message = await self.message()
        selection = json.loads(message["settings"])
        selection["preferred_entry_id"] = VIRTUAL_NOTE_STARTUP_ENTRY_ID
        message["settings"] = json.dumps(selection)
        entered, release = asyncio.Event(), asyncio.Event()
        snapshot = note.settings_snapshot

        async def held_readback():
            if self.store.intent and self.store.intent.completed:
                entered.set()
                await release.wait()
            return await snapshot()

        note.settings_snapshot = held_readback
        sending = asyncio.create_task(self.management_adapter(self.hass, self.client, message))
        read = {"id": 2, "type": "vestahome/board_management", "action": "read_workspace"}
        peer = SimpleNamespace(**(vars(self.client) | {"subscriptions": {}}))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            await self.management_adapter(self.hass, peer, read)
            self.assertEqual(self.replies[-1][1][1], "settings_busy")
        finally:
            release.set()
            await sending
        self.assertEqual(self.replies[-1][0], "result")
        receipt = self.replies[-1][1][1]
        self.assertEqual(receipt["boards"]["preferred_entry_id"], VIRTUAL_NOTE_STARTUP_ENTRY_ID)
        self.assertTrue(receipt["note"]["visible"])
        original = self.store.intent
        await self.management_adapter(self.hass, peer, read)
        self.assertEqual(self.replies[-1], ("result", (2, receipt)))
        self.assertIs(self.store.intent, original)

    async def test_note_settings_reuse_the_authority_lease(self):
        note = self.attach_virtual_note()
        message = await self.virtual_message(revision=0, visible=False)
        dispatch = Mock()
        with patch.dict(
            sys.modules,
            {"homeassistant.helpers.dispatcher": SimpleNamespace(async_dispatcher_send=dispatch)},
        ):
            await self.management_adapter(self.hass, self.client, message)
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
            self.management_adapter(
                self.hass, self.client, await self.virtual_message(revision=1, visible=True)
            )
        )
        async with asyncio.timeout(2):
            await entered.wait()
        another_client = SimpleNamespace(
            user=self.client.user,
            subscriptions={},
            send_error=self.client.send_error,
        )
        await self.management_adapter(
            self.hass,
            another_client,
            {"id": 1, "type": "vestahome/board_management", "action": "read"},
        )
        self.assertEqual(self.replies[-1][1][1], "settings_busy")
        self.client.user.is_admin = False
        release.set()
        await task
        self.assertEqual(self.replies[-1][1][1], "unauthorized")
        self.assertFalse((await note.snapshot())["visible"])

    async def test_virtual_note_settings_rejects_noncanonical_preference_types(self):
        note = self.attach_virtual_note()
        for settings in ({"revision": True, "visible": False}, {"revision": 0, "visible": 0}):
            with self.subTest(settings=settings):
                await self.management_adapter(
                    self.hass,
                    self.client,
                    await self.virtual_message(**settings),
                )
                self.assertEqual(self.replies[-1][1][1], "invalid_board_settings")
        self.assertTrue((await note.snapshot())["visible"])

    async def test_authority_and_membership_are_rechecked_before_dispatch(self):
        for mode in ("disconnect", "revoke", "user", "owner", "shutdown", "boards"):
            with self.subTest(mode=mode):
                await self.asyncSetUp()
                message = await self.message()
                entered, release = asyncio.Event(), asyncio.Event()
                original = self.owner.management.dispatch

                async def gate(*args, entered=entered, release=release, original=original):
                    entered.set()
                    await release.wait()
                    return await original(*args)

                self.owner.management.dispatch = gate
                task = asyncio.create_task(self.management_adapter(self.hass, self.client, message))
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
                    self.entries.entry.title = "Changed at the native owner"
                release.set()
                await task
                self.assertEqual(self.store.writes, 0)
                self.assertNotIn("lease", self.client.subscriptions)
                self.assertEqual(len(self.replies), 0 if mode == "disconnect" else 1)

    async def test_disconnect_after_admission_can_commit_but_never_sends_private_reply(self):
        entered, release = asyncio.Event(), asyncio.Event()

        original = self.transaction._finish

        async def held(intent, admission):
            result = await original(intent, admission)
            entered.set()
            await release.wait()
            return result

        self.transaction._finish = held
        task = asyncio.create_task(
            self.management_adapter(self.hass, self.client, await self.message())
        )
        async with asyncio.timeout(2):
            await entered.wait()
        self.client.subscriptions["lease"]()
        release.set()
        await task
        self.assertEqual(self.store.writes, 1)
        self.assertEqual(self.replies, [])

    async def test_unknown_fields_and_duplicate_json_are_redacted_before_write(self):
        request = await self.message()
        for message in (
            request | {"api_key": "synthetic-secret"},
            request | {"settings": '{"revision":"0","revision":"1"}'},
        ):
            await self.management_adapter(self.hass, self.client, message)
        self.assertEqual(self.store.writes, 0)
        self.assertNotIn("synthetic-secret", str(self.replies))
        self.assertTrue(all(kind == "error" for kind, _ in self.replies))
