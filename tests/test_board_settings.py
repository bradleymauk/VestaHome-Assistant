"""Board preferences over synthetic metadata and disposable private files only."""

import asyncio
import json
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.board_settings_host import BoardSettingsHost, settings_snapshot
from custom_components.vestahome.board_settings_store import BoardSettingsStore, _plain
from custom_components.vestahome.domain.board_settings import (
    MAX_REVISION,
    VIRTUAL_NOTE_STARTUP_ENTRY_ID,
    BoardSettings,
    BoardSettingsError,
    parse_request,
)
from tests.test_animation_player import SocketFreeTestLoop


def draft(state=None, *, preferred="board-a", appearance="White", keys=("board-a",)):
    if state is None:
        state = BoardSettings()
    return {
        "revision": str(state.revision),
        "preferred_entry_id": preferred,
        "appearances": [{"entry_id": key, "appearance": appearance} for key in keys],
    }


class DomainTests(unittest.TestCase):
    def test_complete_draft_roundtrip_is_immutable_and_atomic(self):
        initial = BoardSettings()
        request = draft(keys=("board-a", "board-b"))
        result = initial.edit(request, {"board-a", "board-b"})
        self.assertEqual(result.revision, 1)
        self.assertEqual(result, BoardSettings.from_document(result.document()))
        request["appearances"][0]["appearance"] = "Black"
        self.assertEqual(dict(result.profiles)["board-a"], "White")
        self.assertEqual(initial, BoardSettings())
        self.assertIs(
            result.edit(draft(result, keys=("board-a", "board-b")), {"board-a", "board-b"}), result
        )

    def test_virtual_note_uses_one_preference_and_disables_legacy_fallback_after_clear(self):
        initial = BoardSettings()
        selection = draft(preferred=VIRTUAL_NOTE_STARTUP_ENTRY_ID)
        with self.assertRaises(BoardSettingsError):
            initial.edit(selection, {"board-a"})
        note = initial.edit(selection, {"board-a"}, virtual_note_admitted=True)
        self.assertEqual(BoardSettings.from_document(note.document()), note)
        self.assertNotIn(VIRTUAL_NOTE_STARTUP_ENTRY_ID, dict(note.profiles))
        cleared = note.edit(draft(note, preferred=None), {"board-a"})
        self.assertTrue(cleared.note_startup_migrated)
        self.assertIsNone(cleared.preferred)
        self.assertEqual(BoardSettings.from_document(cleared.document()), cleared)

    def test_bad_values_and_partial_or_changed_membership_never_change_state(self):
        initial = BoardSettings()
        for change in (
            {"revision": "01"},
            {"revision": True},
            {"revision": "1"},
            {"appearances": []},
            {"preferred_entry_id": "unknown"},
            {"api_key": "synthetic-private"},
            {"appearances": [{"entry_id": "board-a", "appearance": "white"}]},
            {"appearances": [{"entry_id": "board-a", "appearance": True}]},
            {"appearances": draft()["appearances"] * 2},
        ):
            with self.subTest(change=tuple(change)), self.assertRaises(BoardSettingsError):
                initial.edit(draft() | change, {"board-a"})
            self.assertEqual(initial, BoardSettings())

    def test_removed_references_survive_without_choosing_another_default(self):
        previous = BoardSettings().edit(draft(), {"board-a"})
        result = previous.edit(draft(previous, keys=("board-b",)), {"board-b"})
        self.assertEqual(result.preferred, "board-a")
        self.assertEqual(dict(result.profiles), {"board-a": "White", "board-b": "White"})
        with self.assertRaises(BoardSettingsError):
            previous.edit(
                draft(previous, preferred="never-configured", keys=("board-b",)), {"board-b"}
            )

    def test_duplicate_json_and_unknown_or_future_document_shapes_are_refused(self):
        for value in (
            '{"revision":"0","revision":"1"}',
            '{"appearances":[{"entry_id":"a","entry_id":"b"}]}',
            "not json",
            "[" * 1500,
        ):
            with self.assertRaises(BoardSettingsError):
                parse_request(value)
        for value in (
            None,
            {},
            BoardSettings().document() | {"version": 2},
            BoardSettings().document() | {"version": True},
            BoardSettings().document() | {"preferred_entry_id": "missing"},
        ):
            with self.assertRaises(BoardSettingsError):
                BoardSettings.from_document(value)

    def test_bounds_and_revision_overflow_fail_explicitly(self):
        with self.assertRaises(BoardSettingsError):
            BoardSettings().edit(
                draft(keys=tuple(f"board-{i}" for i in range(257))),
                {f"board-{i}" for i in range(257)},
            )
        full = BoardSettings(MAX_REVISION)
        with self.assertRaises(BoardSettingsError):
            full.edit(draft(full), {"board-a"})
        with self.assertRaises(BoardSettingsError):
            parse_request(" " * (256 * 1024 + 1))

    def test_snapshot_contains_only_configured_metadata_not_orphan_profiles(self):
        state = BoardSettings(1, (("board-a", "White"), ("old-board", "Black")), "old-board")
        view = settings_snapshot(
            state,
            [{"entry_id": "board-a", "name": "Synthetic", "virtual": False, "available": False}],
        )
        self.assertEqual(view["boards"][0]["appearance"], "White")
        self.assertEqual(view["preferred_entry_id"], "old-board")
        self.assertEqual(len(view["boards"]), 1)


class StoreTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory(prefix="vestahome-settings-test-"))
        self.store = BoardSettingsStore(Path(root) / "boards")
        self.initial = self.store.load()
        self.proposed = self.initial.edit(draft(), {"board-a"})

    def test_browsing_creates_nothing_and_save_reopens_complete_generation(self):
        self.assertFalse(self.store.directory.exists())
        self.store.save(self.initial, self.proposed)
        self.assertEqual(BoardSettingsStore(self.store.directory).load(), self.proposed)
        with patch("custom_components.vestahome.board_settings_store.os.replace") as replace:
            self.assertEqual(self.store.save(self.proposed, self.proposed), self.proposed)
        replace.assert_not_called()

    def test_stale_state_does_not_overwrite_existing_document(self):
        self.store.save(self.initial, self.proposed)
        before = self.store.path.read_bytes()
        with self.assertRaisesRegex(BoardSettingsError, "stale_board_settings"):
            self.store.save(self.initial, self.initial)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_failed_first_save_removes_only_its_own_empty_staging_directory(self):
        with patch(
            "custom_components.vestahome.board_settings_store.os.fsync",
            side_effect=OSError("synthetic"),
        ):
            with self.assertRaises(BoardSettingsError):
                self.store.save(self.initial, self.proposed)
        self.assertFalse(self.store.directory.exists())
        self.assertEqual(self.store.load(), self.initial)

    def test_corrupt_duplicate_future_and_missing_files_are_preserved(self):
        self.store.directory.mkdir()
        with self.assertRaises(BoardSettingsError):
            self.store.load()
        for raw in (
            b"null",
            b"bad json",
            b'{"version":1,"version":2}',
            json.dumps(self.initial.document() | {"version": 2}).encode(),
            b" " * (256 * 1024 + 1),
        ):
            self.store.path.write_bytes(raw)
            with self.assertRaises(BoardSettingsError):
                self.store.load()
            with self.assertRaises(BoardSettingsError):
                self.store.save(self.initial, self.proposed)
            self.assertEqual(self.store.path.read_bytes(), raw)

    def test_failed_flush_or_replace_keeps_previous_generation(self):
        self.store.save(self.initial, self.proposed)
        next_state = self.proposed.edit(draft(self.proposed, appearance="Black"), {"board-a"})
        before = self.store.path.read_bytes()
        for seam in ("os.fsync", "os.replace"):
            with patch(
                "custom_components.vestahome.board_settings_store." + seam,
                side_effect=OSError("synthetic private detail"),
            ):
                with self.assertRaises(BoardSettingsError) as caught:
                    self.store.save(self.proposed, next_state)
            self.assertNotIn("private", str(caught.exception))
            self.assertEqual(self.store.path.read_bytes(), before)
            self.assertEqual(list(self.store.directory.glob(".pending-*")), [])

    def test_error_after_replace_is_unconfirmed_not_proof_of_rollback(self):
        self.store.save(self.initial, self.proposed)
        next_state = self.proposed.edit(draft(self.proposed, appearance="Black"), {"board-a"})
        import os

        original = os.replace

        def committed_then_failed(source, target):
            original(source, target)
            raise OSError("synthetic acknowledgement boundary")

        with patch(
            "custom_components.vestahome.board_settings_store.os.replace",
            side_effect=committed_then_failed,
        ):
            with self.assertRaises(BoardSettingsError):
                self.store.save(self.proposed, next_state)
        self.assertEqual(self.store.load(), next_state)

    def test_regular_looking_windows_reparse_metadata_is_refused(self):
        with patch.object(
            Path,
            "lstat",
            return_value=SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=1024),
        ):
            with self.assertRaises(BoardSettingsError):
                _plain(self.store.path)


class MemoryStore:
    def __init__(self):
        self.state = BoardSettings()
        self.writes = 0

    def load(self):
        return self.state

    def save(self, expected, proposed):
        if self.state != expected:
            raise BoardSettingsError("stale_board_settings")
        self.state = proposed
        self.writes += 1
        return proposed


class HostTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.store = MemoryStore()

        async def execute(call):
            return call()

        self.owner = BoardSettingsHost(self.store, execute)
        await self.owner.read()

    async def test_cancelled_save_remains_busy_and_shutdown_drains_its_owner(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(call):
            entered.set()
            await release.wait()
            return call()

        self.owner.execute = held
        task = asyncio.create_task(self.owner.save(draft(), {"board-a"}))
        try:
            await entered.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            with self.assertRaisesRegex(BoardSettingsError, "settings_busy"):
                await self.owner.read()
            stop = asyncio.create_task(self.owner.async_stop())
            await asyncio.sleep(0)
            self.assertTrue(self.owner.closed)
            self.assertFalse(stop.done())
            release.set()
            await stop
            self.assertEqual(self.store.writes, 1)
            self.assertEqual(self.owner.state.preferred, "board-a")
        finally:
            release.set()
            await self.owner.async_stop()

    async def test_dispatch_admission_rejection_does_not_write(self):
        def denied():
            raise BoardSettingsError("unauthorized")

        with self.assertRaisesRegex(BoardSettingsError, "unauthorized"):
            await self.owner.save(draft(), {"board-a"}, denied)
        self.assertEqual(self.store.writes, 0)
        await self.owner.read()
        self.assertEqual(self.owner.state, BoardSettings())

    async def test_failed_or_uncertain_write_blocks_save_until_validated_read(self):
        original = self.store.save

        def uncertain(expected, proposed):
            original(expected, proposed)
            raise OSError("synthetic internal secret")

        self.store.save = uncertain
        with self.assertRaises(BoardSettingsError):
            await self.owner.save(draft(), {"board-a"})
        self.assertFalse(self.owner.ready)
        with self.assertRaises(BoardSettingsError):
            await self.owner.save(draft(), {"board-a"})
        state = await self.owner.read()
        self.assertEqual(state.revision, 1)
        self.assertEqual(self.store.writes, 1)

    async def test_load_failure_never_admits_defaults_or_saves(self):
        self.owner.ready = False
        self.store.load = lambda: (_ for _ in ()).throw(
            BoardSettingsError("invalid_board_settings")
        )
        with self.assertRaises(BoardSettingsError):
            await self.owner.read()
        with self.assertRaises(BoardSettingsError):
            await self.owner.save(draft(), {"board-a"})
        self.assertEqual(self.store.writes, 0)

    async def test_repeated_cancelled_shutdown_uses_one_deadline_and_keeps_write_owner(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(call):
            entered.set()
            await release.wait()
            return call()

        self.owner.execute = held
        save = asyncio.create_task(self.owner.save(draft(), {"board-a"}))
        try:
            await entered.wait()
            stop = asyncio.create_task(self.owner.async_stop())
            await asyncio.sleep(0)
            deadline = self.owner._stop_deadline
            stop.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await stop
            self.assertTrue(self.owner.closed)
            self.assertTrue(self.owner.busy)
            repeated = asyncio.create_task(self.owner.async_stop())
            await asyncio.sleep(0)
            self.assertEqual(self.owner._stop_deadline, deadline)
            release.set()
            await save
            await repeated
            self.assertEqual(self.store.writes, 1)
        finally:
            release.set()
            await self.owner.async_stop()

    async def test_foreign_loop_cannot_read_cached_state_or_mutate_owner(self):
        with patch(
            "custom_components.vestahome.board_settings_host.asyncio.get_running_loop",
            return_value=object(),
        ):
            with self.assertRaises(BoardSettingsError):
                await self.owner.read()
        self.assertTrue(self.owner.ready)
        self.assertEqual(self.store.writes, 0)
