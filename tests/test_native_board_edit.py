"""Native edits use actual shared SQL, native metadata journal and fake HA lifecycle."""

import asyncio
import sys
import unittest
from functools import partial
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
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.connected_target_presentation import (
    capture as capture_presentation,
)
from custom_components.vestahome.domain.assistant_playground import (
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
    assistant_playground_identity,
)
from custom_components.vestahome.domain.board_save import NativeEdit
from custom_components.vestahome.domain.board_settings import (
    VIRTUAL_NOTE_STARTUP_ENTRY_ID,
    BoardSettingsError,
)
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.shared_settings import SharedSettingsError
from custom_components.vestahome.native_board_edit import OPTION, NativeBoardEdit
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.physical_import import OPTION as IMPORT_OPTION
from custom_components.vestahome.physical_import import PhysicalBoardImport
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.shared_board_application import PENDING
from tests.schedule_due_fixture import target_change
from tests.test_physical_import import PhysicalImportFixture
from tests.test_scheduling import NOW, definition, request


class NativeBoardEditTests(PhysicalImportFixture, unittest.IsolatedAsyncioTestCase):
    async def setup_edit(self):
        await self.setup_import()
        self.native_owner = self.hardware.hass.data[DATA_KEY]
        self.native_store = self.native_owner.store
        self.native_owner.management.hass = self.hardware.hass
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

    async def read_settings(self):
        return await self.worker(lambda: self.native_store._run(self.native_store.backup_snapshot))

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

    async def test_edit_and_import_require_the_current_collection_after_the_settings_read(self):
        await self.setup_edit()
        self.forbid_collection_policy()
        read = self.library.shared_settings.host.read

        async def replaced(admission):
            previous = await read(admission)
            return SimpleNamespace(context=(*previous.context[:2], str(uuid4())))

        for review in (self.review, self.edit_review):
            with (
                self.subTest(review=review.__name__),
                patch.object(self.library.shared_settings.host, "read", replaced),
                self.assertRaisesRegex(LibraryError, "connected_library_changed"),
            ):
                await review()
        self.assertEqual(self.entries.writes, [])
        self.assertEqual(self.creations, [])

    async def test_ready_edit_survives_library_replacement_during_delivery(self):
        await self.setup_edit()
        self.forbid_collection_policy()
        reviewed = await self.edit_review()
        await self.reject_replaced_collection(
            self.native_owner.management,
            "snapshot",
            lambda: self.edit_commit(reviewed),
            at=lambda _: bool(self.entries.reloads),
        )
        writes = list(self.entries.writes)
        self.assertEqual(self.entries.entry.options[OPTION][0]["status"], "ready")
        result = await self.send(
            "admin",
            "native_board_edit_original",
            collection=self.collection,
            operation=self.edit_operation,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(await self.edit_commit(reviewed), result)
        self.assertEqual(self.entries.writes, writes)
        self.assertEqual(self.entries.reloads, ["board-a"])

    async def test_native_originals_are_bounded_actor_bound_and_isolated_after_restart(self):
        await self.setup_edit()
        self.forbid_collection_policy()
        # The same operation UUID is legal in these independent journals.
        operation = self.edit_operation
        association = await self.review(
            operation=operation, profile=self.source | dict(board_id="hardware-board")
        )
        imported = await self.commit(association, credential=None)
        edited = await self.edit_commit(await self.edit_review())
        self.assertEqual((imported["status"], edited["status"]), ("ready", "ready"))
        await self.native_owner.async_stop()
        store = BoardSettingsStore(self.native_store.directory)
        owner = self.hardware.hass.data[DATA_KEY] = BoardSettingsHost(store)
        owner.management = BoardManagement(
            owner, CombinedBoardSave(store, self.worker, self.hardware), self.hardware
        )
        await owner.read()
        self.library.native_board_edit = NativeBoardEdit(self.library, self.hardware)
        self.library.physical_board_import = PhysicalBoardImport(self.library, self.hardware)
        writes, reloads = list(self.entries.writes), list(self.entries.reloads)
        for option, command, actor, expected in (
            (IMPORT_OPTION, "physical_board_import_original", "alice", imported),
            (OPTION, "native_board_edit_original", "admin", edited),
        ):
            with self.subTest(option=option):
                scope = dict(collection=self.collection, operation=operation)
                with patch.object(
                    owner.management, "snapshot", wraps=owner.management.snapshot
                ) as health:
                    self.assertEqual(await self.send(actor, command, **scope), expected)
                    health.assert_awaited_once()
                with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
                    await self.send(actor, command, operation=operation, collection=str(uuid4()))
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    await self.send("owner", command, **scope)
                entry = self.entries.entry
                (row,) = entry.options[option]
                unrelated = row | dict(operation=str(uuid4()))
                for rows in (
                    [row, row],
                    [row, unrelated | dict(fingerprint="bad")],
                    [row, unrelated | dict(status="other")],
                    [row, unrelated | dict(extra=True)],
                    [row, unrelated | dict(revision=True)]
                    if option == OPTION
                    else [row, unrelated | dict(profile={})],
                ):
                    with (
                        patch.dict(entry.options, {option: rows}),
                        self.assertRaisesRegex(LibraryError, "_unavailable"),
                    ):
                        await self.send(actor, command, **scope)
                full = [row | dict(operation=str(uuid4())) for _ in range(256)]
                extra = SimpleNamespace(data=entry.data, options={option: [row]})
                with patch.dict(entry.options, {option: full}):
                    result = await self.send(actor, command, **scope)
                    self.assertEqual(result["status"], "unknown")
                    with (
                        patch.object(self.hardware, "entries", return_value=[entry, extra]),
                        self.assertRaisesRegex(LibraryError, "_limit"),
                    ):
                        await self.send(actor, command, **scope)
        self.assertEqual((self.entries.writes, self.entries.reloads), (writes, reloads))
        self.assertEqual(self.creations, [])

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
        self.assertTrue((await self.worker(self.native_store.load_intent)).completed)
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

    async def test_physical_edit_and_original_require_the_reviewed_product_and_delivery(self):
        await self.setup_edit()
        note = await self.commit(
            await self.review(profile=self.source | dict(device_type="Note", special_bit="Heart"))
        )
        self.devices.note_device = self.device_rows["created-board"]
        for native, target, peer in (
            ("board-a", self.profile["board"], "Note"),
            ("created-board", note["target"], "Flagship"),
        ):
            self.page = await self.call("admin")
            profile = next(row for row in self.page["snapshot"]["boards"] if row["board"] == target)
            self.profile = profile | dict(name=f"Edited {profile['device_type']}")
            self.edit_operation = str(uuid4())
            reviewed = await self.edit_review()
            before = self.coordinators[native]
            reloads = list(self.entries.reloads)
            for changed in (dict(product=peer), dict(virtual=True)):
                with self.subTest(native=native, changed=changed):
                    self.coordinators[native] = SimpleNamespace(**(vars(before) | changed))
                    with self.assertRaisesRegex(LibraryError, "shared_board_unavailable"):
                        await self.edit_commit(reviewed)
                    self.assertEqual(self.entries.reloads, reloads)
                    self.assertNotIn(OPTION, self.entries.rows[native].options)
            self.coordinators[native] = before
            result = await self.edit_commit(reviewed)
            self.assertEqual(result["status"], "ready")
            current = self.coordinators[native]

            async def original():
                return await self.send(
                    "admin",
                    "native_board_edit_original",
                    collection=self.collection,
                    operation=self.edit_operation,
                )

            async def replace_during_read(*_, key=native, owner=current):
                self.coordinators[key] = SimpleNamespace(**vars(owner))
                return True

            with patch(
                "custom_components.vestahome.native_board_configuration.native_healthy",
                replace_during_read,
            ):
                self.assertEqual((await original())["status"], "held")
            self.coordinators[native].product = peer
            held = await original()
            self.assertEqual((held["status"], held["settings"]), ("held", None))
            self.coordinators[native] = current
            self.assertEqual(await original(), result)
            self.assertEqual(self.entries.reloads, [*reloads, native])

    async def test_paired_visibility_uses_admin_review_and_exact_retained_original(self):
        await self.setup_edit()
        await self.start_visibility()
        manager = self.native_owner.management
        target = self.page["snapshot"]["boards"][0]["board"]
        scope = dict(collection=self.collection, target=target, operation=str(uuid4()))
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("alice", "native_board_edit_visibility_review", **scope)
        review = await self.send("admin", "native_board_edit_visibility_review", **scope)
        with self.assertRaisesRegex(LibraryError, "board_settings_changed"):
            await self.send(
                "controller",
                "native_board_edit_visibility_commit",
                **scope,
                baseline=review["baseline"],
                visible=False,
            )
        result = await self.send(
            "admin",
            "native_board_edit_visibility_commit",
            **scope,
            baseline=review["baseline"],
            visible=False,
        )
        self.assertEqual((result["outcome"], result["visible"]), ("committed", False))
        self.assertEqual(manager.transaction.settle_visibility.await_args.args[0], {"board-a"})
        await self.reject_replaced_collection(
            manager.transaction,
            "inspect",
            lambda: self.send("admin", "native_board_edit_visibility_original", **scope),
        )
        original = await self.send("admin", "native_board_edit_visibility_original", **scope)
        self.assertEqual(original, result)
        self.assertFalse((await self.worker(self.native_store.load)).is_visible("board-a"))

        hide_scope = dict(scope)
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
        self.assertEqual(
            await self.send("admin", "native_board_edit_visibility_original", **hide_scope),
            result,
        )
        manager.transaction.settle_visibility.assert_awaited_once()

    async def start_visibility(self, *, initialize_schedule=True):
        service = self.library.service
        self.schedules = service._schedules = ScheduleStore(self.directory / "publication.sqlite3")
        if initialize_schedule:
            await self.worker(self.schedules.initialize)
        self.runtime = ScheduleRuntime(
            service, self.coordinators.get, lambda: "UTC", clock=lambda: NOW
        )
        self.addAsyncCleanup(self.runtime.close)
        self.native_owner.management.transaction.settle_visibility = AsyncMock(
            side_effect=self.settle_visibility
        )

    async def settle_visibility(self, targets, intent, admission):
        await self.runtime.pause_for_visibility(
            targets, board_settings=(self.native_store, intent), admit=admission
        )

    async def reopen_visibility(self, *, recovery=False):
        await self.native_owner.async_stop()
        self.native_store = BoardSettingsStore(self.native_store.directory)
        self.native_owner = self.hardware.hass.data[DATA_KEY] = BoardSettingsHost(self.native_store)
        transaction = CombinedBoardSave(
            self.native_store,
            self.worker,
            self.hardware,
            settle_visibility=self.settle_visibility,
        )
        self.native_owner.management = BoardManagement(
            self.native_owner, transaction, self.hardware, hass=self.hardware.hass
        )
        if not recovery:
            await self.native_owner.read()
        self.schedules = self.library.service._schedules = ScheduleStore(self.schedules.path)
        await self.worker(self.schedules.history.validate_startup)

    async def assert_original_scope(self, scope):
        operation = "native_board_edit_visibility_original"
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("alice", operation, **scope)
        with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
            await self.send("admin", operation, **(scope | {"collection": str(uuid4())}))
        other_actor = await self.send("controller", operation, **scope)
        self.assertEqual(other_actor["outcome"], "missing")
        missing = await self.send("admin", operation, **(scope | {"operation": str(uuid4())}))
        self.assertEqual(missing["outcome"], "missing")
        if scope["target"] != self.profile["board"]:
            other = await self.send(
                "admin", operation, **(scope | {"target": self.profile["board"]})
            )
            self.assertEqual(other["outcome"], "missing")

    async def prepare_scheduled_favorite(self, native):
        manager = self.native_owner.management
        before = await manager.snapshot(lambda: None)
        await manager.dispatch(
            "set_startup",
            dict(
                revision=before["revision"],
                baseline=before["baseline"],
                preferred_entry_id=native,
            ),
            lambda: None,
        )
        self.assertEqual((await self.worker(self.native_store.load)).preferred, native)
        fields = definition(target=native)
        if getattr(self.coordinators[native], "product", None) == "Note":
            fields["message"] = encode(NoteMessage.blank())
        create = request(
            await self.worker(self.schedules.snapshot), id=str(uuid4()), definition=fields
        )
        await self.worker(lambda: self.schedules.mutate(create, NOW, "UTC"))
        return create

    async def prepare_hide(self, target, native):
        await self.start_visibility()
        create = await self.prepare_scheduled_favorite(native)
        hide = dict(target=target, collection=self.collection, operation=str(uuid4()))
        review = await self.send("admin", "native_board_edit_visibility_review", **hide)
        return hide, review, create

    async def test_target_edit_rechecks_library_after_inspection_and_at_prepare(self):
        await self.setup_edit()
        self.forbid_collection_policy()
        await self.start_visibility()
        await self.prepare_scheduled_favorite("board-a")
        before = await self.read_settings()
        scheduled = await self.worker(self.schedules.snapshot)
        names = self.hardware.capture()
        transaction = self.native_owner.management.transaction
        for field, change in (("visibility", dict(visible=False)), ("name", dict(name="Desk"))):
            scope = dict(
                collection=self.collection, target=self.profile["board"], operation=str(uuid4())
            )
            op = "native_board_edit_" + field
            review = await self.send("admin", op + "_review", **scope)

            commit = partial(
                self.send, "admin", op + "_commit", **scope, baseline=review["baseline"], **change
            )

            for method in ("inspect", "execute"):
                with self.subTest(field=field, method=method):
                    await self.reject_replaced_collection(
                        transaction,
                        method,
                        commit,
                        at=(lambda call: getattr(call, "__name__", "") == "prepare")
                        if method == "execute"
                        else None,
                    )
                    self.assertTrue(board_visible(self.hardware.hass, "board-a"))
                    transaction.settle_visibility.assert_not_awaited()
        await self.reopen_visibility()
        self.assertEqual(await self.read_settings(), before)
        self.assertEqual(await self.worker(self.schedules.snapshot), scheduled)
        self.assertEqual(self.hardware.capture(), names)

    async def test_virtual_note_hide_rechecks_library_at_commit(self):
        await self.prepare_both_native_playgrounds()
        self.forbid_collection_policy()
        note = self.library.note_playground
        await target_change(
            note,
            0,
            "create",
            NOW,
            local="2026-10-19T12:11",
            repeat="once",
            timezone="UTC",
            proposed=NoteMessage.blank(),
        )
        before = await note.snapshot(), await note.schedules(), await self.read_settings()
        scope = dict(
            collection=self.collection,
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            operation=str(uuid4()),
        )
        review = await self.send("admin", "native_board_edit_visibility_review", **scope)
        await self.reject_replaced_collection(
            note._store,
            "async_save_with_history",
            lambda: self.send(
                "admin",
                "native_board_edit_visibility_commit",
                **scope,
                baseline=review["baseline"],
                visible=False,
            ),
        )
        await self.reopen_note_visibility()
        note = self.library.note_playground
        self.assertEqual(
            (await note.snapshot(), await note.schedules(), await self.read_settings()), before
        )
        original = await self.send("admin", "native_board_edit_visibility_original", **scope)
        self.assertEqual(original["outcome"], "missing")

    async def assert_lost_hide(self, target, native):
        hide, review, create = await self.prepare_hide(target, native)
        await self.send(
            "admin",
            "native_board_edit_visibility_commit",
            **hide,
            baseline=review["baseline"],
            visible=False,
        )
        hidden = await self.worker(self.native_store.load)
        self.assertFalse(hidden.is_visible(native))
        self.assertIsNone(hidden.preferred)
        self.assertEqual(
            (await self.worker(self.schedules.snapshot))["entries"][0]["state"], "paused"
        )
        show = hide | {"operation": str(uuid4())}
        review = await self.send("controller", "native_board_edit_visibility_review", **show)
        result = await self.send(
            "controller",
            "native_board_edit_visibility_commit",
            **show,
            baseline=review["baseline"],
            visible=True,
        )
        self.assertEqual(result["outcome"], "committed")
        await self.reopen_visibility()
        before = await self.read_settings()
        self.assertEqual(len(before[3]), 2)
        ledger = await self.worker(self.schedules.snapshot)
        paused = ledger["entries"][0]
        self.assertEqual((paused["id"], paused["state"]), (create["id"], "paused"))
        with (
            patch.object(
                self.native_store, "_read_native", wraps=self.native_store._read_native
            ) as lookup,
            patch.object(self.native_owner.management.transaction, "save") as replay,
            patch.object(self.hardware, "apply") as apply,
        ):
            original = await self.send("admin", "native_board_edit_visibility_original", **hide)
            self.assertEqual(
                original,
                dict(
                    target=target, operation=hide["operation"], outcome="committed", visible=False
                ),
            )
            lookup.assert_called_once_with(
                ANY,
                NativeEdit.VISIBILITY,
                (self.actors["admin"].digest.hex(), self.collection, hide["operation"], target),
            )
            replay.assert_not_awaited()
            apply.assert_not_called()
        await self.assert_original_scope(hide)
        review = await self.send("admin", "native_board_edit_visibility_review", **hide)
        with self.assertRaisesRegex(LibraryError, "board_settings_changed"):
            await self.send(
                "admin",
                "native_board_edit_visibility_commit",
                **hide,
                baseline=review["baseline"],
                visible=False,
            )
        self.assertEqual(await self.read_settings(), before)
        self.assertEqual(await self.worker(self.schedules.snapshot), ledger)
        self.assertTrue(board_visible(self.hardware.hass, native))
        self.assertTrue(before[0].is_visible(native))
        self.assertIsNone(before[0].preferred)
        resume = request(ledger, "resume", id=paused["id"], revision=paused["revision"])
        await self.worker(
            lambda: self.schedules.mutate(resume, NOW, "UTC", is_visible=before[0].is_visible)
        )
        resumed = await self.worker(self.schedules.snapshot)
        self.assertEqual(resumed["entries"][0]["state"], "active")
        self.assertEqual(resumed["receipts"][-1]["id"], resume["request_id"])

    async def test_physical_flagship_lost_hide_after_peer_show_and_restart(self):
        await self.setup_edit()
        await self.assert_lost_hide(self.profile["board"], "board-a")

    async def assert_interrupted_hide(self, boundary, committed):
        await self.setup_edit()
        hide, review, _ = await self.prepare_hide(self.profile["board"], "board-a")
        with patch.object(self.schedules, boundary, side_effect=OSError("interrupted")):
            outcome = await self.send(
                "admin",
                "native_board_edit_visibility_commit",
                **hide,
                baseline=review["baseline"],
                visible=False,
            )
        self.assertEqual(outcome["outcome"], "recovery_required")
        await self.reopen_visibility(recovery=True)
        state, _, intent, originals = await self.read_settings()
        self.assertFalse(intent.completed)
        self.assertEqual(state.is_visible("board-a"), not committed)
        self.assertEqual(state.preferred, None if committed else "board-a")
        self.assertEqual([row["visible"] for row in originals], [False] if committed else [])
        ledger = await self.worker(self.schedules.snapshot)
        self.assertEqual(ledger["entries"][0]["state"], "paused" if committed else "active")
        pending = await self.send("admin", "native_board_edit_visibility_original", **hide)
        self.assertEqual(pending["outcome"], "recovery_required")
        self.assertEqual(await self.worker(self.native_store.load_intent), intent)
        self.assertEqual(await self.worker(self.schedules.snapshot), ledger)
        manager = self.native_owner.management
        current = await manager.snapshot(lambda: None)
        await manager.dispatch(
            "finish", {"baseline": current["baseline"], "confirm": True}, lambda: None
        )
        original = await self.send("admin", "native_board_edit_visibility_original", **hide)
        self.assertEqual((original["outcome"], original["visible"]), ("committed", False))
        state, _, intent, originals = await self.read_settings()
        self.assertTrue(intent.completed)
        self.assertIsNone(state.preferred)
        self.assertEqual(len(originals), 1)
        self.assertEqual((await self.worker(self.schedules.snapshot))["entries"][0]["revision"], 2)

    async def test_rollback_leaves_visibility_startup_pause_and_original_for_explicit_finish(self):
        await self.assert_interrupted_hide("_before_commit", False)

    async def test_interrupted_after_commit_keeps_one_original_and_one_pause_on_finish(self):
        await self.assert_interrupted_hide("_after_commit", True)

    async def test_invalid_retained_visibility_never_falls_back_to_the_save_intent(self):
        await self.setup_edit()
        hide, review, _ = await self.prepare_hide(self.profile["board"], "board-a")
        await self.send(
            "admin",
            "native_board_edit_visibility_commit",
            **hide,
            baseline=review["baseline"],
            visible=False,
        )
        current = await self.worker(self.native_store.load_intent)
        self.assertTrue(current.completed)

        def damage_original(connection):
            connection.execute(
                "UPDATE settings_originals SET digest=zeroblob(32) WHERE operation<>'native-save'"
            )

        await self.worker(lambda: self.native_store._run(damage_original, write=True))
        with self.assertRaisesRegex(LibraryError, "invalid_board_settings"):
            await self.send("admin", "native_board_edit_visibility_original", **hide)
        with self.assertRaisesRegex(BoardSettingsError, "invalid_board_settings"):
            await self.read_settings()
        self.assertEqual(await self.worker(self.native_store.load_intent), current)

    async def test_physical_note_lost_hide_after_peer_show_and_restart(self):
        await self.setup_edit()
        reviewed = await self.review(
            profile=self.source | dict(device_type="Note", special_bit="Heart")
        )
        installed = await self.commit(reviewed)
        await self.assert_lost_hide(installed["target"], "created-board")

    def add_virtual_playground(self):
        target = assistant_playground_identity(self.page["snapshot"]["coordinator"])
        self.entries.rows["virtual-a"] = SimpleNamespace(
            entry_id="virtual-a",
            title="Playground",
            domain="vestahome",
            data={"playground": True},
            options={},
            pref_disable_polling=False,
        )
        self.coordinators["virtual-a"] = SimpleNamespace(closed=False, virtual=True)
        self.library.assistant_playground = lambda: AssistantPlaygroundTarget(
            target, "virtual-a", "Heart"
        )
        return target

    async def test_virtual_flagship_lost_hide_after_peer_show_and_restart(self):
        await self.setup_edit()
        await self.assert_lost_hide(self.add_virtual_playground(), "virtual-a")

    async def test_browser_hides_virtual_flagship_before_first_schedule(self):
        await self.setup_edit()
        self.add_virtual_playground()
        await self.start_visibility(initialize_schedule=False)
        manager = self.native_owner.management

        async def management(action, payload=None):
            return await self.native_owner.run_management(
                lambda: manager.dispatch(action, payload, lambda: None)
            )

        before = (await management("read_workspace"))["boards"]
        startup = await management(
            "set_startup",
            {
                "revision": before["revision"],
                "baseline": before["baseline"],
                "preferred_entry_id": "virtual-a",
            },
        )
        saved = await management(
            "save_target",
            {
                "revision": startup["boards"]["revision"],
                "baseline": startup["boards"]["baseline"],
                "entry_id": "virtual-a",
                "visible": False,
            },
        )
        self.assertEqual(saved, await management("read_workspace"))
        self.assertIsNone(saved["boards"]["preferred_entry_id"])
        board = next(row for row in saved["boards"]["boards"] if row["entry_id"] == "virtual-a")
        self.assertIs(board["visible"], False)
        self.assertEqual(await self.worker(self.schedules.snapshot), {"state": "uninitialized"})

    async def reopen_note_visibility(self):
        await self.reopen_visibility()
        repository = await self.worker(lambda: self.schedules.history.repository)
        store = NoteHistoryStore(repository, self.schedules, execute=self.worker)
        self.library.note_playground = NotePlayground(store)
        return store

    async def start_note_visibility(self):
        await self.start_visibility()
        store = await self.reopen_note_visibility()
        await self.worker(store.initialize_note_target)
        return store

    async def prepare_both_native_playgrounds(self):
        from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET

        await self.setup_edit()
        flagship = self.add_virtual_playground()
        self.entries.rows["virtual-a"].modified_at = 0
        self.devices.note_device = SimpleNamespace(id="native-note", area_id="area-a")
        self.device_rows["virtual-a"] = SimpleNamespace(id="native-flagship", area_id="area-b")
        lookup = self.devices.async_get_device_by_identifier
        self.devices.async_get_device_by_identifier = lambda identifier, key: (
            self.devices.note_device
            if identifier == ("vestahome", NOTE_HISTORY_TARGET)
            else lookup(identifier, key)
        )
        await self.start_note_visibility()
        return flagship

    async def test_interrupted_note_rename_reviews_the_proposed_name_before_finish(self):
        await self.prepare_both_native_playgrounds()
        scope = dict(
            collection=self.collection,
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            operation=str(uuid4()),
        )
        review = await self.send("admin", "native_board_edit_name_review", **scope)
        with patch.object(
            self.hardware, "apply", side_effect=BoardSettingsError("board_settings_changed")
        ):
            result = await self.send(
                "admin",
                "native_board_edit_name_commit",
                **scope,
                baseline=review["baseline"],
                name="Studio",
            )
        self.assertEqual(result["outcome"], "recovery_required")
        await self.reopen_visibility(recovery=True)
        manager = self.native_owner.management
        packet = await manager.snapshot(lambda: None)
        self.assertTrue(packet["recovery"]["can_finish"])
        self.assertEqual(packet["recovery"]["requested"]["note_name"], "Studio")
        await manager.transaction.recover(token=packet["baseline"])
        self.assertEqual(
            next(row.note_name for row in self.hardware.capture() if row.virtual), "Studio"
        )

    async def test_target_names_are_independent_and_exact_after_restart(self):
        flagship = await self.prepare_both_native_playgrounds()
        reviewed = await self.review(
            profile=self.source | dict(device_type="Note", special_bit="Heart")
        )
        physical_note = (await self.commit(reviewed))["target"]
        scheduled = await self.prepare_scheduled_favorite("virtual-a")
        ledger = await self.worker(self.schedules.snapshot)
        self.assertEqual(ledger["entries"][0]["id"], scheduled["id"])
        self.library.target_presentation = lambda: capture_presentation(self.hardware)
        self.library.note_playground.native_area = lambda: self.devices.note_device.area_id

        async def peer_catalog():
            packet = await self.send("alice", "targets", collection=self.collection, format=2)
            return {row["id"]: row for row in packet["targets"]}

        expected = await peer_catalog()
        self.assertEqual(
            set(expected),
            {flagship, VIRTUAL_NOTE_PLAYBACK_TARGET_ID, self.profile["board"], physical_note},
        )
        self.assertEqual(expected[flagship]["location"], "Office")
        self.assertEqual(expected[VIRTUAL_NOTE_PLAYBACK_TARGET_ID]["location"], "Living room")
        originals = []
        for target, default, label in (
            (flagship, "Playground Assistant", "Family room"),
            (VIRTUAL_NOTE_PLAYBACK_TARGET_ID, "Playground Assistant Note", "Office"),
            (self.profile["board"], "Shared board", "Den"),
            (physical_note, "Second board", "Loft"),
        ):
            scope = dict(collection=self.collection, target=target, operation=str(uuid4()))
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.send("alice", "native_board_edit_name_review", **scope)
            review = await self.send("admin", "native_board_edit_name_review", **scope)
            self.assertEqual(review["name"], default)
            commit = dict(**scope, baseline=review["baseline"], name=label)
            with self.assertRaisesRegex(LibraryError, "board_settings_changed"):
                await self.send("controller", "native_board_edit_name_commit", **commit)
            response = await self.send("admin", "native_board_edit_name_commit", **commit)
            self.assertEqual((response["outcome"], response["name"]), ("committed", label))
            expected[target]["name"] = label
            self.assertEqual(await peer_catalog(), expected)
            originals.append((scope, response))
        before = self.hardware.capture()
        self.assertEqual(
            {row.entry_id: row.name for row in before},
            {"virtual-a": "Family room", "board-a": "Den", "created-board": "Loft"},
        )
        self.assertEqual(next(row.note_name for row in before if row.virtual), "Office")
        # Each original must describe the committed name even after new HA device
        # aliases arrive while the paired client is offline.
        for entry_id, device in self.device_rows.items():
            device.name_by_user = f"Latest {entry_id}"
        self.devices.note_device.name_by_user = "Latest virtual Note"
        latest = self.hardware.capture()
        self.assertTrue(
            await self.native_owner.management.observe_external_rooms(before, latest, lambda: None)
        )
        expected[flagship]["name"] = "Latest virtual-a"
        expected[VIRTUAL_NOTE_PLAYBACK_TARGET_ID]["name"] = "Latest virtual Note"
        expected[self.profile["board"]]["name"] = "Latest board-a"
        expected[physical_note]["name"] = "Latest created-board"
        self.assertEqual(await peer_catalog(), expected)
        counts = (len(self.entries.writes), len(self.devices.writes))
        await self.reopen_note_visibility()
        self.library.note_playground.native_area = lambda: self.devices.note_device.area_id
        with patch.object(
            self.native_store, "_read_native", wraps=self.native_store._read_native
        ) as inspect:
            for index, (scope, response) in enumerate(originals, 1):
                self.assertEqual(
                    await self.send("admin", "native_board_edit_name_original", **scope), response
                )
                self.assertEqual(inspect.call_count, index)
                inspect.assert_called_with(ANY, NativeEdit.NAME, ANY)
        self.assertEqual(counts, (len(self.entries.writes), len(self.devices.writes)))
        self.assertEqual(self.hardware.capture(), latest)
        row = next(row for row in latest if row.virtual)
        self.assertEqual((row.name, row.note_name), ("Latest virtual-a", "Latest virtual Note"))
        self.assertEqual((row.device_id, row.note_device_id), ("native-flagship", "native-note"))
        self.assertEqual((row.area_id, row.note_area_id), ("area-b", "area-a"))
        self.assertEqual((await self.worker(self.native_store.load)).preferred, "virtual-a")
        self.assertEqual(await self.worker(self.schedules.snapshot), ledger)
        self.assertEqual(await peer_catalog(), expected)

    async def test_rename_does_not_overwrite_external_name_after_review(self):
        await self.setup_edit()
        await self.start_visibility()
        scope = dict(
            collection=self.collection, target=self.profile["board"], operation=str(uuid4())
        )
        review = await self.send("admin", "native_board_edit_name_review", **scope)
        self.devices.device.name_by_user = "From Devices"
        with self.assertRaisesRegex(LibraryError, "board_settings_changed"):
            await self.send(
                "admin",
                "native_board_edit_name_commit",
                **scope,
                baseline=review["baseline"],
                name="Late",
            )
        missing = await self.send("admin", "native_board_edit_name_original", **scope)
        self.assertEqual((missing["name"], missing["outcome"]), ("From Devices", "missing"))
        fresh = await self.send("admin", "native_board_edit_name_review", **scope)
        await self.send(
            "admin",
            "native_board_edit_name_commit",
            **scope,
            baseline=fresh["baseline"],
            name="From desktop",
        )
        self.assertEqual(self.devices.device.name_by_user, "From desktop")

    async def test_virtual_visibility_binds_review_to_registry_device_and_area(self):
        from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET

        await self.setup_edit()
        flagship = self.add_virtual_playground()
        device = SimpleNamespace(id="native-note", area_id="area-a")
        lookup = self.devices.async_get_device_by_identifier

        def resolve(identifier, key):
            if identifier == ("vestahome", NOTE_HISTORY_TARGET) and key == "virtual-a":
                return device
            return lookup(identifier, key)

        self.devices.async_get_device_by_identifier = resolve
        await self.start_note_visibility()
        for target in (VIRTUAL_NOTE_PLAYBACK_TARGET_ID, flagship):
            for field in ("id", "area_id"):
                with self.subTest(target=target, field=field):
                    scope = dict(collection=self.collection, target=target, operation=str(uuid4()))
                    review = await self.send(
                        "admin", "native_board_edit_visibility_review", **scope
                    )
                    previous = getattr(device, field)
                    setattr(device, field, "area-b" if field == "area_id" else "replacement")
                    with self.assertRaisesRegex(LibraryError, "board_settings_changed"):
                        await self.send(
                            "admin",
                            "native_board_edit_visibility_commit",
                            **scope,
                            baseline=review["baseline"],
                            visible=False,
                        )
                    setattr(device, field, previous)
                    original = await self.send(
                        "admin", "native_board_edit_visibility_original", **scope
                    )
                    self.assertEqual((original["outcome"], original["visible"]), ("missing", True))

    async def test_native_pending_hide_blocks_note_review_and_commit_but_not_original(self):
        await self.setup_edit()
        store = await self.start_note_visibility()
        hide = dict(
            collection=self.collection,
            target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            operation=str(uuid4()),
        )
        read, write = "native_board_edit_visibility_review", "native_board_edit_visibility_commit"
        review = await self.send("admin", read, **hide)
        with patch.dict(
            sys.modules,
            {"homeassistant.helpers.dispatcher": SimpleNamespace(async_dispatcher_send=Mock())},
        ):
            hidden = await self.send(
                "admin", write, **hide, baseline=review["baseline"], visible=False
            )
        self.assertEqual(hidden["outcome"], "committed")
        show = hide | dict(operation=str(uuid4()))
        ready = await self.send("admin", read, **show)
        other = hide | dict(operation=str(uuid4()), target=self.profile["board"])
        reviewed = await self.send("admin", read, **other)
        with patch.object(self.schedules, "_before_commit", side_effect=OSError("interrupted")):
            held = await self.send(
                "admin", write, **other, baseline=reviewed["baseline"], visible=False
            )
        self.assertEqual(held["outcome"], "recovery_required")
        pending = await self.read_settings()
        self.assertFalse(pending[2].completed)
        with patch.object(self.library.note_playground, "set_preferences") as replay:
            with self.assertRaisesRegex(LibraryError, "board_save_recovery_required"):
                await self.send("admin", read, **show)
            with self.assertRaisesRegex(LibraryError, "board_save_recovery_required"):
                await self.send("admin", write, **show, baseline=ready["baseline"], visible=True)
            with patch.object(
                store, "async_read_current_original", wraps=store.async_read_current_original
            ) as lookup:
                original = await self.send("admin", "native_board_edit_visibility_original", **hide)
                self.assertEqual(original, hidden)
                lookup.assert_awaited_once_with(
                    (self.actors["admin"].digest.hex(), self.collection, hide["operation"])
                )
            replay.assert_not_awaited()
        self.assertFalse(self.native_owner.ready)
        self.assertEqual(await self.read_settings(), pending)

    async def test_paired_virtual_note_visibility_retains_original_after_show_and_reopen(self):
        await self.prepare_both_native_playgrounds()
        self.library.target_presentation = lambda: capture_presentation(self.hardware)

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
                from custom_components.vestahome.note_playground import STORAGE_KEY
                from tests.note_history_fixture import edit_note_profile

                self.hardware.hass.data[STORAGE_KEY] = note
                await edit_note_profile(self.native_owner, "White", None)
            finally:
                release_catalog.set()
            with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
                await pending
        self.assertEqual((await note_row())["appearance"], "White")
        await target_change(
            note,
            0,
            "create",
            NOW,
            local="2026-10-19T12:11",
            repeat="once",
            timezone="UTC",
            proposed=NoteMessage.blank(),
        )
        manager = self.native_owner.management

        async def verify(admission):
            return note.startup_visibility_revision, admission

        manager.verify_note_startup = verify
        before = await manager.snapshot(lambda: None)
        await manager.dispatch(
            "set_startup",
            {
                "revision": before["revision"],
                "baseline": before["baseline"],
                "preferred_entry_id": VIRTUAL_NOTE_STARTUP_ENTRY_ID,
            },
            lambda: None,
        )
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
            await self.send(
                "admin",
                "native_board_edit_visibility_commit",
                **scope,
                baseline=review["baseline"],
                visible=False,
            )
            self.assertFalse((await note_row())["visible"])
            self.assertIsNone((await self.worker(self.native_store.load)).preferred)
            self.assertEqual((await note.schedules())["entries"][0]["state"], "paused")
            for operation in ("target_current", "target_observed"):
                with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
                    await self.send(
                        "admin",
                        operation,
                        collection=self.collection,
                        target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                    )
            hidden_operation = dict(scope)
            await self.reopen_note_visibility()
            scope["operation"] = str(uuid4())
            with self.assertRaisesRegex(LibraryError, "board_settings_changed"):
                await self.send(
                    "admin",
                    "native_board_edit_visibility_commit",
                    **scope,
                    baseline=review["baseline"],
                    visible=True,
                )
            review = await self.send("controller", "native_board_edit_visibility_review", **scope)
            shown = await self.send(
                "controller",
                "native_board_edit_visibility_commit",
                **scope,
                baseline=review["baseline"],
                visible=True,
            )
            self.assertTrue(shown["visible"])
            self.assertTrue((await note_row())["visible"])
        store = await self.reopen_note_visibility()
        note = self.library.note_playground
        with (
            patch.object(
                store, "async_read_current_original", wraps=store.async_read_current_original
            ) as lookup,
            patch.object(note, "set_preferences") as replay,
        ):
            result = await self.send(
                "admin", "native_board_edit_visibility_original", **hidden_operation
            )
            self.assertEqual((result["outcome"], result["visible"]), ("committed", False))
            lookup.assert_awaited_once_with(
                (self.actors["admin"].digest.hex(), self.collection, hidden_operation["operation"])
            )
            replay.assert_not_awaited()
        await self.assert_original_scope(hidden_operation)
        snapshot = await note.snapshot()
        self.assertTrue(snapshot["visible"])
        self.assertNotIn("favorite", snapshot)
        self.assertEqual(snapshot["revision"], 4)
        self.assertIsNone((await self.worker(self.native_store.load)).preferred)
        paused = await note.schedules()
        self.assertEqual(paused["entries"][0]["state"], "paused")
        resumed = await target_change(
            note, paused["revision"], "resume", NOW, row_id=paused["entries"][0]["id"]
        )
        self.assertEqual(resumed["entries"][0]["state"], "active")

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
        self.assertIsNone(await self.worker(self.native_store.load_intent))
        self.assertTrue((await self.worker(self.native_store.load)).is_visible("board-a"))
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
        await self.start_visibility()
        transaction = self.native_owner.management.transaction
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
                committed = await self.worker(self.native_store.load)
                result = await self.send("admin", "native_board_edit_visibility_original", **scope)
                self.assertEqual((result["outcome"], result["visible"]), ("committed", visible))
                self.assertEqual(await self.worker(self.native_store.load), committed)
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

    async def test_current_prefill_and_edit_bind_the_effective_device_label(self):
        await self.setup_edit()
        self.profile = self.page["snapshot"]["boards"][0]
        self.devices.device.name_by_user = "Kitchen"
        current = await self.edit_review(room="current")
        self.assertEqual(current["profile"]["name"], "Kitchen")
        self.devices.device.name_by_user = "Office"
        with self.assertRaisesRegex(LibraryError, "shared_board_registry_changed"):
            await self.send(
                "admin",
                "native_board_edit_review",
                collection=self.collection,
                operation=self.edit_operation,
                revision=self.page["snapshot"]["revision"],
                profile=current["profile"],
                room=current["room"],
                expected_name="Kitchen",
            )
        self.assertEqual(self.devices.writes, [])

    async def test_physical_edit_does_not_erase_a_device_rename_during_unload(self):
        await self.setup_edit()
        review = await self.edit_review()
        unload = self.entries.async_unload

        async def renamed(target):
            self.devices.device.name_by_user = "Changed in Devices"
            return await unload(target)

        self.entries.async_unload = renamed
        self.assertEqual((await self.edit_commit(review))["status"], "held")
        self.assertEqual(self.devices.device.name_by_user, "Changed in Devices")
        self.assertEqual(self.entries.entry.title, "Shared board")
        self.assertEqual(self.devices.writes, [])
        original = await self.send(
            "admin",
            "native_board_edit_original",
            collection=self.collection,
            operation=self.edit_operation,
        )
        self.assertEqual(original["status"], "held")
        self.assertEqual(self.entries.reloads, [])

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
        self.forbid_collection_policy()
        result = await self.edit_commit(await self.edit_review())
        self.assertEqual(result["status"], "ready")
        writes = list(self.entries.writes)
        await self.worker(
            lambda: self.roles.change(
                self.roles.read()["revision"],
                lambda value: value["groups"].update(
                    {value["computers"]["admin"]["group"]: "User"}
                ),
                lambda: None,
            )
        )

        async def original():
            return await self.send(
                "admin",
                "native_board_edit_original",
                collection=self.collection,
                operation=self.edit_operation,
            )

        await self.reject_replaced_collection(self.native_owner.management, "snapshot", original)
        self.assertEqual(await original(), result)
        self.assertEqual(self.entries.writes, writes)
        self.assertEqual(self.entries.reloads, ["board-a"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.edit_review()
