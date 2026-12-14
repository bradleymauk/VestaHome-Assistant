"""Combined-save fault boundaries; synthetic owners and disposable paths only."""

import asyncio
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.board_save_journal import BoardSaveJournal
from custom_components.vestahome.board_save_transaction import CombinedBoardSave
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.domain.board_save import BoardSaveIntent, NativeBoardSettings
from custom_components.vestahome.domain.board_settings import BoardSettings, BoardSettingsError
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_board_settings import MemoryStore, draft


def intent():
    before = BoardSettings()
    old = NativeBoardSettings("board-a", "Original", False, "device-a", None, True)
    new = replace(old, name="Updated", area_id="area-a", polling=False)
    return BoardSaveIntent(before, before.edit(draft(), {"board-a"}), (old,), (new,))


class DomainTests(unittest.TestCase):
    def test_hide_clears_favorite_and_show_does_not_restore_it(self):
        initial = intent()
        visible = initial.after
        self.assertTrue(visible.is_visible("board-a"))
        hidden = visible.edit(draft(visible), {"board-a"}, hidden_entry_ids=["board-a"])
        self.assertFalse(hidden.is_visible("board-a"))
        self.assertIsNone(hidden.preferred)
        change = replace(initial, before=visible, after=hidden, native_before=initial.native_after)
        restored = BoardSaveIntent.from_document(change.document()).after
        self.assertEqual(restored, hidden)
        with self.assertRaises(BoardSettingsError):
            restored.edit(draft(restored), {"board-a"})
        shown = restored.edit(draft(restored, preferred=None), {"board-a"}, hidden_entry_ids=[])
        self.assertTrue(shown.is_visible("board-a"))
        self.assertIsNone(shown.preferred)

    def test_special_bit_survives_journal_roundtrip_and_defaults_legacy_to_heart(self):
        value = intent()
        updated = replace(
            value, native_after=(replace(value.native_after[0], special_bit="Degree"),)
        )
        self.assertEqual(BoardSaveIntent.from_document(updated.document()), updated)
        self.assertEqual(value.native_before[0].special_bit, "Heart")
        self.assertTrue(updated.accepts(updated.before, updated.native_before))
        self.assertTrue(updated.accepts(updated.after, updated.native_after))
        for invalid in ("Unknown", "", None, 0):
            document = updated.document()
            document["native_after"][0]["special_bit"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(BoardSettingsError):
                BoardSaveIntent.from_document(document)

    def test_roundtrip_and_secret_free_exact_field_admission(self):
        value = intent()
        self.assertEqual(BoardSaveIntent.from_document(value.document()), value)
        for key in ("api_key", "data", "options", "message"):
            document = value.document()
            document["native_after"][0][key] = "synthetic-private"
            with self.subTest(key=key), self.assertRaises(BoardSettingsError):
                BoardSaveIntent.from_document(document)
        self.assertNotIn("Updated", repr(value))
        self.assertNotIn("Original", repr(value.native_before[0]))

    def test_native_note_edits_retain_product_and_require_heart(self):
        value = intent()
        original = replace(value.native_before[0], product="Note")
        changed = replace(value.native_after[0], product="Note")
        edit = replace(value, native_before=(original,), native_after=(changed,))
        self.assertEqual(BoardSaveIntent.from_document(edit.document()), edit)
        for invalid in (
            replace(changed, special_bit="Degree").document(),
            replace(changed, product="Flagship").document(),
        ):
            document = edit.document()
            document["native_after"] = [invalid]
            with self.assertRaises(BoardSettingsError):
                BoardSaveIntent.from_document(document)

    def test_recovery_accepts_only_recorded_endpoints_per_field(self):
        value = intent()
        mixed = replace(value.native_before[0], area_id="area-a")
        self.assertTrue(value.accepts(value.before, (mixed,)))
        self.assertTrue(value.accepts(value.after, value.native_after))
        for current in (
            replace(mixed, name="Unrelated edit"),
            replace(mixed, device_id="replacement"),
            replace(mixed, virtual=True),
            replace(mixed, area_id="other-area"),
        ):
            self.assertFalse(value.accepts(value.before, (current,)))
        self.assertFalse(value.accepts(value.before, ()))

    def test_journal_cannot_mutate_identity_or_invent_preference_history(self):
        for field, replacement in (
            ("entry_id", "other"),
            ("device_id", "other"),
            ("virtual", True),
            ("name", ""),
            ("name", "a\nprivate"),
            ("polling", 1),
        ):
            document = intent().document()
            document["native_after"][0][field] = replacement
            with self.subTest(field=field), self.assertRaises(BoardSettingsError):
                BoardSaveIntent.from_document(document)
        document = intent().document()
        document["after"]["revision"] = "12"
        with self.assertRaises(BoardSettingsError):
            BoardSaveIntent.from_document(document)


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.journal = BoardSaveJournal(Path(self.temporary.name) / "transactions")

    def test_first_read_is_side_effect_free_and_clear_retains_tombstone(self):
        self.assertIsNone(self.journal.load())
        self.assertFalse(self.journal.directory.exists())
        value = intent()
        self.assertEqual(self.journal.replace(None, value), value)
        self.assertEqual(self.journal.load(), value)
        self.journal.replace(value, None)
        self.assertIsNone(self.journal.load())
        self.assertTrue(self.journal.path.is_file())

    def test_missing_and_non_sqlite_journal_never_reset(self):
        self.journal.directory.mkdir()
        with self.assertRaises(BoardSettingsError):
            self.journal.load()
        old = b'{"version":3,"pending":null}'
        self.journal.path.write_bytes(old)
        with self.assertRaises(BoardSettingsError):
            self.journal.replace(None, intent())
        self.assertEqual(self.journal.path.read_bytes(), old)

    def test_stale_expected_and_lost_acknowledgement_preserve_exact_intent(self):
        value = intent()
        self.journal.replace(None, value)
        with self.assertRaisesRegex(BoardSettingsError, "stale_board_settings"):
            self.journal.replace(None, None)
        completed = replace(value, completed=True)
        with (
            patch.object(BoardSettingsStore, "_after_commit", side_effect=OSError("lost reply")),
            self.assertRaises(BoardSettingsError),
        ):
            self.journal.replace(value, completed)
        self.assertEqual(BoardSaveJournal(self.journal.directory).load(), completed)

    def test_failed_commit_leaves_original_intent_and_settings(self):
        value = intent()
        store = BoardSettingsStore(self.journal.directory)
        store.save(value.before, value.after)
        self.journal.replace(None, value)
        with (
            patch.object(BoardSettingsStore, "_before_commit", side_effect=OSError("synthetic")),
            self.assertRaisesRegex(BoardSettingsError, "^settings_unavailable$"),
        ):
            self.journal.replace(value, replace(value, completed=True))
        self.assertEqual(self.journal.load(), value)
        self.assertEqual(store.load(), value.after)

    def test_corrupt_intent_fails_closed_without_erasing_evidence(self):
        value = intent()
        self.journal.replace(None, value)
        with closing(sqlite3.connect(self.journal.path)) as connection:
            connection.execute(
                "UPDATE settings_originals SET digest=zeroblob(32) WHERE operation='native-save'"
            )
            connection.commit()
        before = self.journal.path.read_bytes()
        with self.assertRaisesRegex(BoardSettingsError, "^invalid_board_settings$"):
            self.journal.load()
        with self.assertRaises(BoardSettingsError):
            self.journal.replace(None, value)
        self.assertEqual(self.journal.path.read_bytes(), before)

    def test_settings_and_exact_intent_share_one_database(self):
        store = BoardSettingsStore(self.journal.directory)
        value = intent()
        store.save(value.before, value.after)
        self.journal.replace(None, value)
        self.assertEqual(list(self.journal.directory.iterdir()), [store.path])
        self.assertEqual(self.journal.load(), value)
        self.assertEqual(store.load(), value.after)


class MemoryJournal:
    def __init__(self):
        self.value = None
        self.writes = 0

    def load(self):
        return self.value

    def replace(self, expected, proposed):
        if self.value != expected:
            raise BoardSettingsError("stale_board_settings")
        self.value = proposed
        self.writes += 1
        return proposed


class NativeOwner:
    def __init__(self, value):
        self.rows = value.native_before
        self.effects = 0
        self.reloads = 0
        self.fail = False

    def capture(self):
        return self.rows

    def apply(self, old, new):
        if not old.accepts_intermediate(self.rows[0], new):
            raise BoardSettingsError("board_settings_changed")
        self.rows = (new,)
        self.effects += 1
        if self.fail:
            raise OSError("synthetic private native failure")

    async def reload(self, entry_id):
        self.reloads += 1


class TransactionTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        self.intent = intent()
        self.store, self.journal = MemoryStore(), MemoryJournal()
        self.native = NativeOwner(self.intent)

        async def execute(call):
            return call()

        self.owner = CombinedBoardSave(self.store, self.journal, execute, self.native)

    async def test_visibility_recovery_requires_schedule_pause_before_settings_commit(self):
        initial = self.intent
        change = replace(
            initial,
            after=initial.before.edit(
                draft(preferred=None), {"board-a"}, hidden_entry_ids=["board-a"]
            ),
            native_after=initial.native_before,
        )
        with self.assertRaisesRegex(BoardSettingsError, "settings_unavailable"):
            await self.owner.save(change)
        self.assertIsNone(self.journal.value)

        async def interrupted(_targets, _intent, _admission):
            raise OSError("synthetic ledger interruption")

        self.owner.settle_visibility = interrupted
        with self.assertRaises(BoardSettingsError):
            await self.owner.save(change)
        self.assertEqual(self.store.state, change.before)
        self.assertEqual(self.journal.value, change)
        token = self.owner.review_token(change.before, change)
        with self.assertRaisesRegex(BoardSettingsError, "board_save_recovery_required"):
            await self.owner.recover(token=token, keep_current=True)

        async def settle(targets, intent, admission):
            admission()
            self.assertEqual(targets, {"board-a"})
            self.assertEqual(self.store.state, change.before)
            self.store.save(intent.before, intent.after)

        self.owner.settle_visibility = settle
        self.assertEqual(await self.owner.recover(token=token), change.after)
        self.assertEqual(self.journal.value, replace(change, completed=True))

    async def test_prepare_precedes_native_effect_and_completed_receipt_retains_recovery_evidence(
        self,
    ):
        original = self.native.apply

        def guarded(old, new):
            self.assertEqual(self.journal.value, self.intent)
            original(old, new)

        self.native.apply = guarded
        result = await self.owner.save(self.intent)
        self.assertEqual(result, self.intent.after)
        self.assertEqual(self.native.reloads, 1)
        self.assertEqual(self.journal.value, replace(self.intent, completed=True))
        self.assertEqual(self.journal.writes, 2)

    async def test_partial_native_failure_requires_explicit_recovery_never_automatic_replay(self):
        self.native.fail = True
        with self.assertRaises(BoardSettingsError) as failure:
            await self.owner.save(self.intent)
        self.assertNotIn("private", str(failure.exception))
        self.assertEqual(self.store.state, self.intent.before)
        self.assertEqual(self.journal.value, self.intent)
        self.assertEqual(await self.owner.inspect(), (self.intent.before, self.intent))
        with self.assertRaisesRegex(BoardSettingsError, "board_save_recovery_required"):
            await self.owner.save(self.intent)
        self.assertEqual(self.native.effects, 1)
        self.native.fail = False
        self.assertEqual(await self.owner.recover(), self.intent.after)
        self.assertEqual(self.journal.value, replace(self.intent, completed=True))

    async def test_unrelated_native_edit_blocks_recovery_without_overwrite(self):
        self.journal.value = self.intent
        self.native.rows = (replace(self.intent.native_before[0], name="External"),)
        with self.assertRaisesRegex(BoardSettingsError, "board_save_recovery_required"):
            await self.owner.recover()
        self.assertEqual(self.native.effects, 0)
        self.assertEqual(self.journal.value, self.intent)

    async def test_permission_loss_after_prepare_preserves_recovery_and_does_not_apply(self):
        def admission():
            if self.journal.value is not None:
                raise BoardSettingsError("unauthorized")

        with self.assertRaisesRegex(BoardSettingsError, "unauthorized"):
            await self.owner.save(self.intent, admission)
        self.assertEqual(self.journal.value, self.intent)
        self.assertEqual(self.native.effects, 0)

    async def test_cancelled_caller_cannot_release_busy_gate_or_abandon_prepare(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def execute(call):
            if call.__name__ == "<lambda>":
                entered.set()
                await release.wait()
            return call()

        self.owner.execute = execute
        task = asyncio.create_task(self.owner.save(self.intent))
        try:
            await entered.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            with self.assertRaisesRegex(BoardSettingsError, "settings_busy"):
                await self.owner.inspect()
            release.set()
            await self.owner._pending
            self.assertEqual(self.store.state, self.intent.after)
            self.assertEqual(self.journal.value, replace(self.intent, completed=True))
        finally:
            release.set()

    async def test_shutdown_closes_before_drain_and_preserves_prepared_intent(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def execute(call):
            if call.__name__ == "<lambda>":
                entered.set()
                await release.wait()
            return call()

        self.owner.execute = execute
        task = asyncio.create_task(self.owner.save(self.intent))
        await entered.wait()
        stop = asyncio.create_task(self.owner.async_stop())
        await asyncio.sleep(0)
        self.assertTrue(self.owner.closed)
        release.set()
        with self.assertRaises(BoardSettingsError):
            await task
        await stop
        self.assertEqual(self.journal.value, self.intent)
        self.assertEqual(self.native.effects, 0)

    async def test_stale_before_image_and_prepare_failure_have_no_native_effects(self):
        self.native.rows = (replace(self.intent.native_before[0], name="External"),)
        with self.assertRaises(BoardSettingsError):
            await self.owner.save(self.intent)
        self.assertEqual(self.journal.writes, 0)
        self.assertEqual(self.native.effects, 0)
        self.native.rows = self.intent.native_before
        self.journal.replace = lambda expected, proposed: (_ for _ in ()).throw(
            OSError("synthetic")
        )
        with self.assertRaises(BoardSettingsError):
            await self.owner.save(self.intent)
        self.assertEqual(self.native.effects, 0)

    async def test_restart_after_native_debounced_writes_were_lost_can_recover_receipt(self):
        await self.owner.save(self.intent)
        self.native.rows = self.intent.native_before
        restarted = CombinedBoardSave(self.store, self.journal, self.owner.execute, self.native)
        state, receipt = await restarted.inspect()
        self.assertEqual(state, self.intent.after)
        self.assertTrue(receipt.completed)
        with self.assertRaisesRegex(BoardSettingsError, "board_save_recovery_required"):
            await restarted.save(self.intent)
        self.assertEqual(await restarted.recover(), self.intent.after)
        self.assertEqual(self.native.rows, self.intent.native_after)

    async def test_next_save_replaces_completed_receipt_only_after_validating_all_owners(self):
        await self.owner.save(self.intent)
        next_state = self.intent.after.edit(
            draft(self.intent.after, appearance="Black"), {"board-a"}
        )
        next_intent = BoardSaveIntent(
            self.intent.after,
            next_state,
            self.intent.native_after,
            (replace(self.intent.native_after[0], name="Next"),),
        )
        self.assertEqual(await self.owner.save(next_intent), next_state)
        self.assertEqual(self.journal.value, replace(next_intent, completed=True))

    async def test_metadata_replace_ack_failure_keeps_intent_and_recovers_without_second_generation(
        self,
    ):
        original = self.store.save

        def uncertain(expected, proposed):
            original(expected, proposed)
            raise OSError("synthetic acknowledgement failure")

        self.store.save = uncertain
        with self.assertRaises(BoardSettingsError):
            await self.owner.save(self.intent)
        self.assertEqual(self.store.state, self.intent.after)
        self.assertEqual(self.journal.value, self.intent)
        self.store.save = original
        await self.owner.recover()
        self.assertEqual(self.store.state.revision, 1)
