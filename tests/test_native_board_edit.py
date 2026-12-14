"""Native edits use actual shared SQL, native metadata journal and fake HA lifecycle."""

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, Mock, patch
from uuid import uuid4

from custom_components.vestahome.board_management import BoardManagement
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_host import (
    DATA_KEY,
    BoardSettingsHost,
    board_visible,
)
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.native_board_edit import OPTION, NativeBoardEdit
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.shared_board_application import PENDING
from tests.test_board_save import MemoryJournal
from tests.test_board_settings import MemoryStore
from tests.test_physical_import import PhysicalImportFixture


class NativeBoardEditTests(PhysicalImportFixture, unittest.IsolatedAsyncioTestCase):
    async def setup_edit(self):
        await self.setup_import()

        async def execute(call):
            return call()

        self.native_store, self.native_journal = MemoryStore(), MemoryJournal()
        self.native_owner = BoardSettingsHost(self.native_store)
        transaction = CombinedBoardSave(
            self.native_store, self.native_journal, execute, self.hardware
        )
        self.hardware.hass.data = {DATA_KEY: self.native_owner}
        self.native_owner.management = BoardManagement(
            self.native_owner, transaction, self.hardware, hass=self.hardware.hass
        )
        await self.native_owner.read()
        self.library.native_board_edit = NativeBoardEdit(self.library, self.hardware)

        async def unload(target):
            self.coordinators.pop(target, None)
            return True

        self.entries.async_unload = unload
        self.page = await self.call("admin")
        self.profile = self.page["snapshot"]["boards"][0] | dict(
            name="Changed board", appearance="White", special_bit="Degree"
        )
        self.edit_operation = str(uuid4())

    async def edit_review(self, actor="admin", room=None):
        return await self.send(
            actor,
            "native_board_edit_review",
            collection=self.collection,
            operation=self.edit_operation,
            revision=self.page["snapshot"]["revision"],
            profile=self.profile,
            room=room,
        )

    async def edit_commit(self, reviewed, actor="admin"):
        with patch.dict(
            sys.modules, {"homeassistant.const": SimpleNamespace(CONF_API_KEY="api_key")}
        ):
            return await self.send(
                actor,
                "native_board_edit_commit",
                collection=self.collection,
                operation=self.edit_operation,
                revision=reviewed["revision"],
                profile=reviewed["profile"],
                room=reviewed["room"],
                review=reviewed["review"],
            )

    async def test_admin_edit_saves_portable_and_native_fields_and_explicit_no_room(self):
        await self.setup_edit()
        reviewed = await self.edit_review()
        self.assertEqual(reviewed["profile"]["location"], "Not set")
        result = await self.edit_commit(reviewed)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(set(result["settings"]), {"collection", "snapshot", "available"})
        row = self.hardware.capture()[0]
        self.assertEqual(
            (row.name, row.area_id, row.special_bit), ("Changed board", None, "Degree")
        )
        self.assertEqual(self.entries.entry.data["api_key"], "existing-private-key")
        self.assertNotIn(PENDING, self.entries.entry.options)
        self.assertTrue(self.native_journal.value.completed)
        self.assertEqual(self.entries.entry.options[OPTION][0]["status"], "ready")
        original = await self.send(
            "admin",
            "native_board_edit_original",
            collection=self.collection,
            operation=self.edit_operation,
        )
        self.assertEqual(original, result)
        self.assertEqual(await self.edit_commit(reviewed), result)
        self.assertEqual(self.entries.reloads, ["board-a"])
        self.assertIsNone(self.library.board_configuration.pending)

    async def test_paired_visibility_uses_admin_review_and_exact_retained_original(self):
        await self.setup_edit()
        manager = self.native_owner.management
        manager.transaction.execute = self.worker
        manager.transaction.settle_visibility = AsyncMock(side_effect=self.settle_visibility)
        target = self.page["snapshot"]["boards"][0]["board"]
        scope = dict(collection=self.collection, target=target, operation=str(uuid4()))
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("alice", "native_board_edit_visibility_review", **scope)
        review = await self.send("admin", "native_board_edit_visibility_review", **scope)
        result = await self.send(
            "admin",
            "native_board_edit_visibility_commit",
            **scope,
            baseline=review["baseline"],
            visible=False,
        )
        self.assertEqual((result["outcome"], result["visible"]), ("committed", False))
        self.assertEqual(manager.transaction.settle_visibility.await_args.args[0], {"board-a"})
        original = await self.send("admin", "native_board_edit_visibility_original", **scope)
        self.assertEqual(original, result)
        self.assertFalse(self.native_store.state.is_visible("board-a"))

        scope["operation"] = str(uuid4())
        with self.assertRaisesRegex(LibraryError, "board_settings_changed"):
            await self.send(
                "admin",
                "native_board_edit_visibility_commit",
                **scope,
                baseline=review["baseline"],
                visible=True,
            )
        review = await self.send("admin", "native_board_edit_visibility_review", **scope)
        shown = await self.send(
            "admin",
            "native_board_edit_visibility_commit",
            **scope,
            baseline=review["baseline"],
            visible=True,
        )
        self.assertEqual((shown["outcome"], shown["visible"]), ("committed", True))
        manager.transaction.settle_visibility.assert_awaited_once()

    async def settle_visibility(self, _targets, intent, admission):
        admission()
        self.native_store.save(intent.before, intent.after)

    async def test_paired_virtual_note_visibility_retains_original_after_show_and_reopen(self):
        await self.setup_edit()
        private_root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = private_root / "history.sqlite"
        history = HistoryRepository(path)
        await self.worker(history.create)

        async def reopen():
            repository = HistoryRepository(path)
            await self.worker(repository.validate_startup)
            self.library.note_playground = NotePlayground(
                NoteHistoryStore(repository, execute=self.worker)
            )

        await reopen()
        physical_native = self.hardware.capture()[0].entry_id
        self.library.target_presentation = lambda: {physical_native: ("physical", "Living room")}

        async def note_row():
            catalog = await self.send("admin", "targets", collection=self.collection, format=2)
            return next(
                row for row in catalog["targets"] if row["id"] == VIRTUAL_NOTE_PLAYBACK_TARGET_ID
            )

        self.assertEqual((await note_row())["product"], "Note")
        self.assertEqual((await note_row())["kind"], "playground")
        self.assertTrue((await note_row())["visible"])
        note = self.library.note_playground
        snapshot_captured, release_catalog = asyncio.Event(), asyncio.Event()
        capture = note.target_presentation

        async def held_catalog():
            metadata = await capture()
            snapshot_captured.set()
            await release_catalog.wait()
            return metadata

        with patch.object(note, "target_presentation", held_catalog):
            pending = asyncio.create_task(note_row())
            try:
                await asyncio.wait_for(snapshot_captured.wait(), timeout=5)
                profile = {"appearance": "White", "area_id": None}
                self.assertTrue((await note.set_preferences(0, profile=profile))["committed"])
            finally:
                release_catalog.set()
            with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
                await pending
        self.assertEqual((await note_row())["appearance"], "White")
        scope = dict(
            collection=self.collection,
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            operation=str(uuid4()),
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("alice", "native_board_edit_visibility_review", **scope)
        review = await self.send("admin", "native_board_edit_visibility_review", **scope)
        notify = Mock()
        with patch.dict(
            sys.modules,
            {"homeassistant.helpers.dispatcher": SimpleNamespace(async_dispatcher_send=notify)},
        ):
            hide = await self.send(
                "admin",
                "native_board_edit_visibility_commit",
                **scope,
                baseline=review["baseline"],
                visible=False,
            )
            self.assertFalse(hide["visible"])
            self.assertFalse((await note_row())["visible"])
            for operation in ("target_current", "target_observed"):
                with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
                    await self.send(
                        "admin",
                        operation,
                        collection=self.collection,
                        target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                    )
            hidden_operation = dict(scope)
            await reopen()
            self.assertEqual(
                await self.send("admin", "native_board_edit_visibility_original", **scope), hide
            )
            scope["operation"] = str(uuid4())
            with self.assertRaisesRegex(LibraryError, "board_settings_changed"):
                await self.send(
                    "admin",
                    "native_board_edit_visibility_commit",
                    **scope,
                    baseline=review["baseline"],
                    visible=True,
                )
            review = await self.send("admin", "native_board_edit_visibility_review", **scope)
            shown = await self.send(
                "admin",
                "native_board_edit_visibility_commit",
                **scope,
                baseline=review["baseline"],
                visible=True,
            )
            self.assertTrue(shown["visible"])
            self.assertTrue((await note_row())["visible"])
        await reopen()
        self.assertEqual(
            await self.send("admin", "native_board_edit_visibility_original", **hidden_operation),
            hide,
        )
        snapshot = await self.library.note_playground.snapshot()
        self.assertTrue(snapshot["visible"])
        self.assertFalse(snapshot["favorite"])
        self.assertEqual(snapshot["revision"], 3)

    async def test_selected_room_assigns_native_device_and_canonical_shared_label(self):
        await self.setup_edit()
        rooms = await self.send("admin", "board_settings_rooms", collection=self.collection)
        reviewed = await self.edit_review(room=dict(id="area-b", revision=rooms["revision"]))
        self.assertEqual(reviewed["profile"]["location"], "Office")
        result = await self.edit_commit(reviewed)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(self.devices.device.area_id, "area-b")
        self.assertEqual(result["settings"]["snapshot"]["boards"][0]["location"], "Office")

    async def test_paired_hide_revocation_at_prepare_keeps_board_visible(self):
        await self.setup_edit()
        manager = self.native_owner.management
        pause = manager.transaction.settle_visibility = AsyncMock()
        target = self.page["snapshot"]["boards"][0]["board"]
        scope = dict(collection=self.collection, target=target, operation=str(uuid4()))
        review = await self.send("admin", "native_board_edit_visibility_review", **scope)

        async def revoke_before_prepare(call):
            if call.__name__ == "prepare":
                await self.worker(
                    lambda: self.roles.change(
                        self.roles.read()["revision"],
                        lambda value: value["computers"]["admin"].update(approved=False),
                        lambda: None,
                    )
                )
            return await self.worker(call)

        manager.transaction.execute = revoke_before_prepare
        with self.assertRaises(LibraryError):
            await self.send(
                "admin",
                "native_board_edit_visibility_commit",
                **scope,
                baseline=review["baseline"],
                visible=False,
            )
        self.assertIsNone(self.native_journal.value)
        self.assertTrue(self.native_store.state.is_visible("board-a"))
        self.assertTrue(board_visible(self.hardware.hass, "board-a"))
        pause.assert_not_awaited()

    async def test_note_visibility_recovers_discarded_hide_and_show_replies(self):
        await self.setup_edit()
        reviewed = await self.review(
            profile=self.source | dict(device_type="Note", special_bit="Heart")
        )
        installed = await self.commit(reviewed)
        self.assertEqual(installed["status"], "ready")
        self.assertEqual(installed["profile"]["device_type"], "Note")
        transaction = self.native_owner.management.transaction
        transaction.execute = self.worker
        transaction.settle_visibility = AsyncMock(side_effect=self.settle_visibility)
        target = installed["target"]
        scope = dict(collection=self.collection, target=target)
        for visible in (False, True):
            with self.subTest(visible=visible):
                scope["operation"] = str(uuid4())
                review = await self.send("admin", "native_board_edit_visibility_review", **scope)
                await self.send(
                    "admin",
                    "native_board_edit_visibility_commit",
                    **scope,
                    baseline=review["baseline"],
                    visible=visible,
                )
                committed = self.native_store.state
                result = await self.send("admin", "native_board_edit_visibility_original", **scope)
                self.assertEqual((result["outcome"], result["visible"]), ("committed", visible))
                self.assertEqual(self.native_store.state, committed)
                self.assertEqual(board_visible(self.hardware.hass, "created-board"), visible)
        transaction.settle_visibility.assert_awaited_once_with({"created-board"}, ANY, ANY)

    def use_live_rooms(self):
        self.library.connected_board_settings.rooms = lambda: dict(
            floors=[],
            rooms=[
                dict(id=row["area_id"], name=row["name"], floor=None, icon=None)
                for row in self.hardware.areas()
            ],
        )

    async def test_current_room_prefill_uses_device_id_not_duplicate_or_portable_label(self):
        await self.setup_edit()
        self.profile = self.page["snapshot"]["boards"][0]
        self.hardware.area_registry.async_get_area("area-b").name = "Living room"
        self.devices.device.area_id = "area-b"
        self.use_live_rooms()
        before = await self.worker(self.library.shared_settings.host.store.snapshot)
        reviewed = await self.edit_review(room="current")
        self.assertEqual(reviewed["room"]["id"], "area-b")
        self.assertEqual(reviewed["room"]["revision"], reviewed["rooms"]["revision"])
        self.assertEqual(reviewed["profile"], self.profile)
        self.assertEqual(
            await self.worker(self.library.shared_settings.host.store.snapshot), before
        )
        self.assertEqual(self.entries.writes, [])
        result = await self.edit_commit(reviewed)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(self.devices.device.area_id, "area-b")

    async def test_current_no_room_and_literal_not_set_room_remain_distinct(self):
        await self.setup_edit()
        self.profile = self.page["snapshot"]["boards"][0]
        self.hardware.area_registry.async_get_area("area-b").name = "Not set"
        self.use_live_rooms()
        self.devices.device.area_id = None
        unset = await self.edit_review(room="current")
        self.assertIsNone(unset["room"])
        self.assertEqual(unset["profile"]["location"], "Not set")
        self.devices.device.area_id = "area-b"
        named = await self.edit_review(room="current")
        self.assertEqual(named["room"]["id"], "area-b")
        self.assertEqual(named["profile"]["location"], "Not set")
        self.assertNotEqual(named["review"], unset["review"])
        self.assertEqual(self.entries.writes, [])
        self.assertEqual((await self.edit_commit(named))["status"], "ready")
        self.assertEqual(self.devices.device.area_id, "area-b")

    async def test_current_prefill_canonical_profile_commits_with_its_review_token(self):
        await self.setup_edit()
        self.profile = self.page["snapshot"]["boards"][0]
        self.devices.device.area_id = "area-b"
        reviewed = await self.edit_review(room="current")
        self.assertEqual(reviewed["room"]["id"], "area-b")
        self.assertEqual(reviewed["profile"]["location"], "Office")
        self.assertEqual(self.profile["location"], "Living room")
        self.assertEqual((await self.edit_commit(reviewed))["status"], "ready")
        self.assertEqual(self.devices.device.area_id, "area-b")

    async def test_current_prefill_rejects_dirty_profile_and_missing_native_room(self):
        await self.setup_edit()
        with self.assertRaisesRegex(LibraryError, "shared_board_changed"):
            await self.edit_review(room="current")
        self.profile = self.page["snapshot"]["boards"][0]
        self.devices.device.area_id = "missing-room"
        with self.assertRaisesRegex(LibraryError, "shared_board_registry_changed"):
            await self.edit_review(room="current")
        self.assertEqual(self.entries.writes, [])
        self.assertNotIn(OPTION, self.entries.entry.options)

    async def test_current_prefill_long_room_keeps_bounded_profile_and_cannot_commit(self):
        await self.setup_edit()
        self.profile = self.page["snapshot"]["boards"][0]
        self.hardware.area_registry.async_get_area("area-a").name = "L" * 101
        self.use_live_rooms()
        reviewed = await self.edit_review(room="current")
        self.assertEqual(reviewed["room"]["id"], "area-a")
        self.assertEqual(reviewed["profile"], self.profile)
        self.assertEqual(
            next(row for row in reviewed["rooms"]["rooms"] if row["id"] == "area-a")["name"],
            "L" * 101,
        )
        with self.assertRaises((LibraryError, SharedSettingsError)):
            await self.edit_commit(reviewed)
        self.assertEqual(self.entries.writes, [])
        self.assertNotIn(OPTION, self.entries.entry.options)
        # Choosing explicit No room supplies a normal bounded canonical review.
        cleared = await self.edit_review(room=None)
        self.assertIsNone(cleared["room"])
        self.assertEqual((await self.edit_commit(cleared))["status"], "ready")

    async def test_current_prefill_utf16_long_room_is_readable_without_truncation(self):
        await self.setup_edit()
        self.profile = self.page["snapshot"]["boards"][0]
        name = "\U0001f600" * 51
        self.hardware.area_registry.async_get_area("area-a").name = name
        self.use_live_rooms()
        reviewed = await self.edit_review(room="current")
        self.assertEqual(reviewed["profile"], self.profile)
        self.assertEqual(
            next(row for row in reviewed["rooms"]["rooms"] if row["id"] == "area-a")["name"],
            name,
        )
        with self.assertRaises((LibraryError, SharedSettingsError)):
            await self.edit_commit(reviewed)

    async def test_current_sentinel_cannot_commit_or_grant_non_admin_prefill(self):
        await self.setup_edit()
        self.profile = self.page["snapshot"]["boards"][0]
        reviewed = await self.edit_review(room="current")
        for actor in ("alice", "owner"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.edit_review(actor, room="current")
        with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
            await self.edit_commit(reviewed | dict(room="current"))
        self.assertEqual(self.entries.writes, [])
        self.assertNotIn(OPTION, self.entries.entry.options)

    async def test_duplicate_name_room_move_keeps_portable_revision_and_receipt_chain_unchanged(
        self,
    ):
        await self.setup_edit()
        self.profile = self.page["snapshot"]["boards"][0]
        self.hardware.area_registry.async_get_area("area-b").name = "Living room"
        self.library.connected_board_settings.rooms = lambda: dict(
            floors=[],
            rooms=[
                dict(id=row["area_id"], name=row["name"], floor=None, icon=None)
                for row in self.hardware.areas()
            ],
        )
        rooms = await self.send("admin", "board_settings_rooms", collection=self.collection)
        reviewed = await self.edit_review(room=dict(id="area-b", revision=rooms["revision"]))
        store = self.library.shared_settings.host.store
        before = await self.worker(store.snapshot)
        result = await self.edit_commit(reviewed)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(self.devices.device.area_id, "area-b")
        self.assertEqual(result["settings"]["snapshot"], self.page["snapshot"])
        self.assertEqual(await self.worker(store.snapshot), before)
        self.assertTrue(self.entries.entry.options[OPTION][0]["native_only"])
        with self.assertRaises((LibraryError, SharedSettingsError)):
            await self.call(
                "admin",
                "board_settings_update",
                operation=str(uuid4()),
                revision=self.page["snapshot"]["revision"],
                profile=self.profile,
                confirmed=True,
            )

    async def test_no_room_with_already_unset_portable_location_has_historical_native_only_original(
        self,
    ):
        await self.setup_edit()
        profile = self.page["snapshot"]["boards"][0] | dict(location="Not set")
        await self.call(
            "admin",
            "board_settings_update",
            operation=str(uuid4()),
            revision=self.page["snapshot"]["revision"],
            profile=profile,
            confirmed=True,
        )
        self.page = await self.call("admin")
        self.profile = self.page["snapshot"]["boards"][0]
        result = await self.edit_commit(await self.edit_review())
        self.assertEqual(result["status"], "ready")
        self.assertIsNone(self.devices.device.area_id)
        self.assertEqual(result["settings"]["snapshot"], self.page["snapshot"])
        later = self.profile | dict(name="Later portable name")
        await self.call(
            "admin",
            "board_settings_update",
            operation=str(uuid4()),
            revision=self.page["snapshot"]["revision"],
            profile=later,
            confirmed=True,
        )
        original = await self.send(
            "admin",
            "native_board_edit_original",
            collection=self.collection,
            operation=self.edit_operation,
        )
        self.assertEqual(original, result)
        self.assertEqual((await self.call("admin"))["snapshot"]["revision"], "3")

    async def test_initial_import_right_does_not_grant_user_owner_native_edit(self):
        await self.setup_edit()
        for actor in ("alice", "owner"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.edit_review(actor)
        self.assertNotIn(OPTION, self.entries.entry.options)
        self.assertEqual(self.entries.writes, [])

    async def test_native_change_after_review_rejects_before_shared_or_native_write(self):
        await self.setup_edit()
        reviewed = await self.edit_review()
        self.devices.device.area_id = "area-b"
        with self.assertRaises(LibraryError):
            await self.edit_commit(reviewed)
        self.assertEqual((await self.call("admin"))["snapshot"], self.page["snapshot"])
        self.assertNotIn(OPTION, self.entries.entry.options)

    async def test_native_failure_after_sql_is_held_original_and_never_replayed(self):
        await self.setup_edit()
        reviewed = await self.edit_review()
        self.entries.async_unload = AsyncMock(return_value=False)
        result = await self.edit_commit(reviewed)
        self.assertEqual(result["status"], "held")
        self.assertIsNone(result["settings"])
        self.assertTrue(self.entries.entry.options[PENDING])
        self.assertEqual(
            (await self.call("admin"))["snapshot"]["boards"][0]["name"], "Changed board"
        )
        original = await self.send(
            "admin",
            "native_board_edit_original",
            collection=self.collection,
            operation=self.edit_operation,
        )
        self.assertEqual(original, result)
        self.assertEqual(await self.edit_commit(reviewed), result)
        self.entries.async_unload.assert_awaited_once()

    async def test_endpoint_edit_verifies_existing_native_key_before_any_receipt_or_write(self):
        await self.setup_edit()
        self.profile["endpoint"] = "http://192.0.2.20"
        reviewed = await self.edit_review()
        self.hardware.verify_changes = AsyncMock(
            side_effect=LibraryError("synthetic_endpoint_failure")
        )
        with self.assertRaises(LibraryError):
            await self.edit_commit(reviewed)
        self.hardware.verify_changes.assert_awaited_once()
        self.assertNotIn(OPTION, self.entries.entry.options)
        self.assertEqual((await self.call("admin"))["snapshot"], self.page["snapshot"])

    async def test_cancelled_waiter_does_not_abandon_claimed_native_edit(self):
        await self.setup_edit()
        reviewed = await self.edit_review()
        entered, release = asyncio.Event(), asyncio.Event()
        unload = self.entries.async_unload

        async def held(target):
            entered.set()
            await release.wait()
            return await unload(target)

        self.entries.async_unload = held
        task = asyncio.create_task(self.edit_commit(reviewed))
        await asyncio.wait_for(entered.wait(), 3)
        retained = self.library.board_configuration.pending
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(retained.done())
        release.set()
        await asyncio.wait_for(asyncio.shield(retained), 3)
        original = await self.send(
            "admin",
            "native_board_edit_original",
            collection=self.collection,
            operation=self.edit_operation,
        )
        self.assertEqual(original["status"], "ready")
        self.assertEqual(self.entries.reloads, ["board-a"])

    async def test_role_change_during_endpoint_verification_denies_phase_write(self):
        await self.setup_edit()
        self.profile["endpoint"] = "http://192.0.2.20"
        reviewed = await self.edit_review()

        async def revoke(*_args):
            await self.worker(
                lambda: self.roles.change(
                    self.roles.read()["revision"],
                    lambda value: value["groups"].update(
                        {value["computers"]["admin"]["group"]: "User"}
                    ),
                    lambda: None,
                )
            )

        self.hardware.verify_changes = revoke
        with self.assertRaises(LibraryError):
            await self.edit_commit(reviewed)
        self.assertNotIn(OPTION, self.entries.entry.options)
        self.assertEqual(self.entries.writes, [])

    async def test_demoted_admin_can_lookup_own_ready_original_but_cannot_edit(self):
        await self.setup_edit()
        result = await self.edit_commit(await self.edit_review())
        self.assertEqual(result["status"], "ready")
        await self.worker(
            lambda: self.roles.change(
                self.roles.read()["revision"],
                lambda value: value["groups"].update(
                    {value["computers"]["admin"]["group"]: "User"}
                ),
                lambda: None,
            )
        )
        self.assertEqual(
            await self.send(
                "admin",
                "native_board_edit_original",
                collection=self.collection,
                operation=self.edit_operation,
            ),
            result,
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.edit_review()
