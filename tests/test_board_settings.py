"""Board preferences over synthetic metadata and disposable private files only."""

import sqlite3
import stat
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.board_settings_store import BoardSettingsStore, _plain
from custom_components.vestahome.domain.board_settings import (
    MAX_REVISION,
    VIRTUAL_NOTE_STARTUP_ENTRY_ID,
    BoardSettings,
    BoardSettingsError,
    parse_request,
)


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

    def test_virtual_note_uses_one_preference_and_clears_its_visibility_binding(self):
        initial = BoardSettings()
        selection = draft(preferred=VIRTUAL_NOTE_STARTUP_ENTRY_ID)
        with self.assertRaises(BoardSettingsError):
            initial.edit(selection, {"board-a"})
        note = initial.edit(selection, {"board-a"}, virtual_note_admitted=True)
        self.assertEqual(BoardSettings.from_document(note.document()), note)
        self.assertNotIn(VIRTUAL_NOTE_STARTUP_ENTRY_ID, dict(note.profiles))
        cleared = note.edit(draft(note, preferred=None), {"board-a"})
        self.assertIsNone(cleared.preferred)
        self.assertEqual(cleared.note_startup_revision, 0)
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
            BoardSettings().document() | {"version": 3},
            BoardSettings().document() | {"version": True},
            BoardSettings().document() | {"note_startup_revision": "1"},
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


class StoreTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory(prefix="vestahome-settings-test-"))
        self.store = BoardSettingsStore(Path(root))
        self.initial = self.store.load()
        self.proposed = self.initial.edit(draft(), {"board-a"})

    def test_missing_publication_marker_never_reinitializes_settings(self):
        self.store.save(self.initial, self.proposed)
        self.store._publication._marker.unlink()
        before = self.store.path.read_bytes()
        for store in (self.store, BoardSettingsStore(self.store.directory)):
            with self.assertRaises(BoardSettingsError):
                store.load()
            with self.assertRaises(BoardSettingsError):
                store.save(self.initial, self.proposed)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_prior_sqlite_schema_is_refused_without_rewriting(self):
        self.store.save(self.initial, self.proposed)
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("PRAGMA user_version=2")
        before = self.store.path.read_bytes()
        with self.assertRaisesRegex(BoardSettingsError, "invalid_board_settings"):
            self.store.load()
        with self.assertRaisesRegex(BoardSettingsError, "invalid_board_settings"):
            self.store.save(self.initial, self.proposed)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_browsing_creates_nothing_and_save_reopens_complete_generation(self):
        self.assertFalse(self.store.path.exists())
        self.store.save(self.initial, self.proposed)
        self.assertEqual(BoardSettingsStore(self.store.directory).load(), self.proposed)
        before = self.store.path.read_bytes()
        self.assertEqual(self.store.save(self.proposed, self.proposed), self.proposed)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_stale_state_does_not_overwrite_existing_database(self):
        self.store.save(self.initial, self.proposed)
        before = self.store.path.read_bytes()
        second = BoardSettingsStore(self.store.directory)
        with self.assertRaisesRegex(BoardSettingsError, "stale_board_settings"):
            second.save(self.initial, self.initial)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_rollback_of_first_settings_save_retains_registered_publication_store(self):
        with (
            patch.object(self.store, "_before_commit", side_effect=OSError("synthetic")),
            self.assertRaises(BoardSettingsError),
        ):
            self.store.save(self.initial, self.proposed)
        before = self.store.path.read_bytes()
        self.assertEqual(BoardSettingsStore(self.store.directory).load(), self.initial)
        self.assertTrue(self.store._publication._marker.is_file())
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_corrupt_missing_and_future_databases_are_preserved(self):
        self.store.save(self.initial, self.proposed)
        self.store.path.unlink()
        with self.assertRaises(BoardSettingsError):
            self.store.load()
        future = bytearray(100)
        future[:16] = b"SQLite format 3\\0"
        future[60:64] = (2).to_bytes(4, "big")
        future[68:72] = (0x56484253).to_bytes(4, "big")
        for raw in (b"", b"bad file", future):
            self.store.path.write_bytes(raw)
            with self.assertRaises(BoardSettingsError):
                self.store.load()
            with self.assertRaises(BoardSettingsError):
                self.store.save(self.initial, self.proposed)
            self.assertEqual(self.store.path.read_bytes(), raw)

    def test_commit_failure_keeps_previous_generation(self):
        self.store.save(self.initial, self.proposed)
        next_state = self.proposed.edit(draft(self.proposed, appearance="Black"), {"board-a"})
        before = self.store.path.read_bytes()
        with (
            patch.object(self.store, "_before_commit", side_effect=OSError("private detail")),
            self.assertRaises(BoardSettingsError) as caught,
        ):
            self.store.save(self.proposed, next_state)
        self.assertNotIn("private", str(caught.exception))
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_error_after_commit_is_unconfirmed_and_reopens_new_generation(self):
        self.store.save(self.initial, self.proposed)
        next_state = self.proposed.edit(draft(self.proposed, appearance="Black"), {"board-a"})
        with (
            patch.object(self.store, "_after_commit", side_effect=OSError("lost acknowledgement")),
            self.assertRaises(BoardSettingsError),
        ):
            self.store.save(self.proposed, next_state)
        self.assertEqual(BoardSettingsStore(self.store.directory).load(), next_state)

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
        self.intent = None
        self.intent_writes = 0

    def inspect(self):
        return self.load(), self.intent

    def replace_intent(self, expected, proposed):
        if self.intent != expected:
            raise BoardSettingsError("stale_board_settings")
        self.intent = proposed
        self.intent_writes += 1
        return proposed

    def load(self):
        return self.state

    def save(self, expected, proposed):
        if self.state != expected:
            raise BoardSettingsError("stale_board_settings")
        self.state = proposed
        self.writes += 1
        return proposed
