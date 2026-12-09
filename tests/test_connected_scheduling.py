"""Connected schedules use real disposable ledgers and fake providers only."""

import asyncio
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_library_browser import with_reviewer
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_SCHEDULE_STORE_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.domain.shared_settings import SharedSettings
from custom_components.vestahome.errors import DeliveryUncertain
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import RESTORE_HOLD, ScheduleStore
from custom_components.vestahome.schedule_wire import dispatch
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import MemoryStore, frame_with
from tests.test_scheduling import NOW, definition, request
from tests.test_shared_settings import BOARD, BOARDS, ZONES, initial


class ConnectedScheduleTests(ConnectedLibraryFixture, unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def asyncSetUp(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.store = ScheduleStore(self.directory / "schedules.sqlite3")
        await self.worker(self.store.initialize)
        self.library = LibraryHost(
            InstallationRepository(self.repository.database._path),
            self.worker,
            schedules=self.store,
        )
        await self.library.async_start()
        await self.library.async_attach_connected_library(self.roles, live)
        self.addAsyncCleanup(self.library.async_stop, None)
        policy = await self.send("alice", "policy")
        value = initial().document()
        value["collection"] = policy["collection"]
        value["quiet_hours"]["time_zone"] = "UTC"
        settings = SharedSettings(json.dumps(value).encode())
        settings_store = SharedSettingsStore(self.directory / "shared-settings", settings.context)
        await self.worker(partial(settings_store.initialize, settings, BOARDS, ZONES))
        self.library.shared_settings = SimpleNamespace(
            host=SharedSettingsHost(settings_store, self.worker),
            zones=ZONES,
        )
        self.binding = BoardBindings({BOARD: "synthetic"}, frozenset({BOARD}))

        async def stopped():
            pass

        self.library.board_provisioning = SimpleNamespace(
            host=SimpleNamespace(
                current_bindings=lambda: self.binding, begin_close=live, stop=stopped
            ),
        )
        self.sends = []
        self.send_options = []
        self.before_send = None
        self.uncertain = False

        async def publish(message, *, admission, **options):
            if self.before_send is not None:
                await self.before_send()
            admission()
            self.sends.append(message)
            self.send_options.append(options)
            if self.uncertain:
                raise DeliveryUncertain()

        self.target = SimpleNamespace(closed=False, async_publish=publish)
        self.now = NOW
        self.library.scheduler = ScheduleRuntime(
            self.library.service,
            lambda target: self.target if target == "synthetic" else None,
            lambda: "UTC",
            clock=lambda: self.now,
        )
        await self.library.async_attach_connected_schedules(live)
        before = await self.worker(self.store.snapshot)
        self.snapshot = await self.send(
            "controller",
            "schedule_initialize",
            confirmed=True,
            store_id=before["store_id"],
            generation=str(before["generation"]),
        )

    async def send(self, actor, op, **values):
        if op.startswith("schedule"):
            values["collection"] = (await self.send(actor, "policy"))["collection"]
        response = await self.library.connected_library.request(
            self.actors[actor],
            json.dumps(dict(version=2, op=op, **values)),
            live,
        )
        return json.loads(response)["result"]

    def install_virtual_note(self):
        test = self

        class TransactionalStore(MemoryStore):
            async def async_save_with_history(self, data, captures, *, before_commit, **_):
                if before_commit is not None:
                    await test.worker(before_commit)
                await self.async_save(data)

        note = self.library.note_playground = NotePlayground(TransactionalStore())
        return note

    async def test_virtual_note_quiet_approval_retime_and_due_execution(self):
        note = self.install_virtual_note()
        target = VIRTUAL_NOTE_SCHEDULE_STORE_ID
        due = (datetime.now(UTC) + timedelta(days=1)).replace(
            hour=12, minute=0, second=0, microsecond=0
        )
        frame = frame_with("A").to_data()
        create = dict(
            op="create",
            store_id=target,
            generation="0",
            request_id=str(uuid4()),
            id=str(uuid4()),
            definition=dict(
                target_id=target,
                local=due.strftime("%Y-%m-%dT%H:%M"),
                repeat="once",
                message=frame,
                options={},
            ),
        )
        queued = await self.send(
            "alice", "schedule_change", product="Note", change=create, private=True, confirmed=False
        )
        blocked_id = str(uuid4())
        blocked = due - timedelta(minutes=5)
        queued = await self.send(
            "alice",
            "schedule_change",
            product="Note",
            private=False,
            confirmed=False,
            change=create
            | dict(
                generation=str(queued["revision"]),
                id=blocked_id,
                request_id=str(uuid4()),
                definition=create["definition"] | {"local": blocked.strftime("%Y-%m-%dT%H:%M")},
            ),
        )
        settings = await self.send("admin", "quiet_hours")
        quiet = settings["quiet_hours"]
        quiet["enabled"] = True
        for day in quiet["days"]:
            day.update(enabled=True, start_minute=0, end_minute=1439)
        await self.send(
            "admin",
            "quiet_hours_update",
            collection=settings["collection"],
            operation=str(uuid4()),
            revision=settings["revision"],
            quiet_hours=quiet,
        )
        tomorrow = due + timedelta(days=1)
        change = create | dict(
            generation=str(queued["revision"]),
            request_id=str(uuid4()),
            id=str(uuid4()),
            definition=create["definition"] | {"local": tomorrow.strftime("%Y-%m-%dT%H:%M")},
        )
        with self.assertRaisesRegex(LibraryError, "quiet_hours"):
            await self.send(
                "alice",
                "schedule_change",
                product="Note",
                change=change,
                private=False,
                confirmed=True,
            )
        admin = await self.send("admin", "policy")
        later = due + timedelta(minutes=5)
        retime = dict(
            product="Note",
            store_id=target,
            target_id=target,
            generation=str(queued["revision"]),
            revision=str(queued["revision"]),
            policy_revision=admin["policy_revision"],
            id=create["id"],
            operation=str(uuid4()),
            local=later.strftime("%Y-%m-%dT%H:%M"),
            repeat="once",
            confirmed=False,
        )
        with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
            await self.send("admin", "schedule_retime", **retime)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("admin", "schedule_retime", **(retime | {"policy_revision": "0"}))
        settled = await self.send("admin", "schedule_retime", **(retime | {"confirmed": True}))
        redacted = next(row for row in settled["entries"] if row["id"] == create["id"])
        self.assertTrue(
            redacted["redacted"] and redacted["can_retime"] and redacted["quiet_approved"]
        )
        self.assertNotIn("frame_fingerprint", redacted)
        original = await self.send(
            "admin",
            "schedule_original",
            product="Note",
            store_id=target,
            operation=retime["operation"],
        )
        self.assertEqual(original["receipt"], settled["receipt"])
        review = self.library.connected_library.review_note_schedule_execution
        before = await note.snapshot()
        await note.dispatch_schedules(blocked, review_owned=review)
        self.assertEqual((await note.snapshot())["frame"], before["frame"])
        missed = next(row for row in (await note.schedules())["entries"] if row["id"] == blocked_id)
        self.assertEqual(missed["state"], "missed")
        self.assertTrue(missed["quiet_blocked"])
        await note.dispatch_schedules(later, review_owned=review)
        self.assertEqual((await note.snapshot())["frame"], frame)

    async def test_virtual_note_uses_group_access_and_redacts_peer_previews(self):
        note = self.install_virtual_note()
        target = VIRTUAL_NOTE_SCHEDULE_STORE_ID
        row = str(uuid4())
        due = (datetime.now(UTC) + timedelta(days=1)).replace(second=0, microsecond=0)
        local = due.strftime("%Y-%m-%dT%H:%M")
        create = dict(
            op="create",
            store_id=target,
            generation="0",
            request_id=str(uuid4()),
            id=row,
            definition=dict(
                target_id=target,
                local=local,
                repeat="daily",
                message=frame_with("A").to_data(),
                options={},
            ),
        )
        created = await self.send(
            "alice", "schedule_change", product="Note", change=create, private=True, confirmed=False
        )
        self.assertTrue(created["entries"][0]["can_edit"])
        for peer, can_cancel in (("bob", False), ("admin", True), ("controller", True)):
            page = await self.send(peer, "schedules", product="Note")
            self.assertTrue(page["entries"][0]["redacted"])
            self.assertFalse(page["entries"][0]["can_edit"])
            self.assertEqual(page["entries"][0]["can_cancel"], can_cancel)
            self.assertNotIn("frame_fingerprint", page["entries"][0])
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.send(peer, "schedule_get", product="Note", generation="1", id=row)
        state = await note._store.async_load()
        missed = state["schedules"][0] | {
            "id": str(uuid4()),
            "state": "missed",
            "series": row,
            "repeat": "once",
            "clock_gap": False,
            "quiet_blocked": True,
        }
        await note._store.async_save(state | {"schedules": [missed]})
        hidden = (await self.send("admin", "schedules", product="Note"))["entries"][0]
        self.assertNotIn("quiet_blocked", hidden)
        self.assertNotIn("clock_gap", hidden)
        shown = (await self.send("alice", "schedules", product="Note"))["entries"][0]
        self.assertTrue(shown["quiet_blocked"])
        await note._store.async_save(state)
        review = await self.send(
            "controller", "computer_review", kind="link", source="alice", target="bob"
        )
        await self.send(
            "controller", "computer_commit", operation=str(uuid4()), review=review, confirmed=True
        )
        shown = await self.send("bob", "schedule_get", product="Note", generation="1", id=row)
        self.assertEqual(shown["frame"], frame_with("A").to_data())

        async def review_execution(rows):
            return await self.library.connected_library.review_note_schedule_execution(rows)

        roles = await self.worker(self.roles.read)
        await self.worker(
            partial(self.roles.set_approval, roles["revision"], "alice", False, before_commit=live)
        )
        await self.library.note_playground.dispatch_schedules(due, review_owned=review_execution)
        paused = await self.send("bob", "schedules", product="Note")
        self.assertEqual(paused["entries"][0]["state"], "paused")
        self.assertTrue(paused["entries"][0]["can_edit"])

        change = dict(
            op="delete",
            store_id=target,
            generation=str(paused["revision"]),
            request_id=str(uuid4()),
            id=row,
            confirm=True,
        )
        denied = await self.send("admin", "schedules", product="Note")
        self.assertTrue(denied["entries"][0]["can_cancel"])
        cancelled = await self.send(
            "admin", "schedule_change", product="Note", change=change, private=True, confirmed=True
        )
        self.assertEqual(cancelled["entries"], [])
        receipt = await self.send(
            "admin",
            "schedule_original",
            product="Note",
            store_id=target,
            operation=change["request_id"],
        )
        self.assertEqual(receipt["receipt"], cancelled["receipt"])

    async def test_browser_virtual_note_schedule_uses_connected_policy_and_original(self):
        self.install_virtual_note()
        library = self.library
        target = VIRTUAL_NOTE_SCHEDULE_STORE_ID
        due = (datetime.now(UTC) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        operations = []
        bindings = []
        closed = []
        carrier = library.connected_library
        original_request = carrier.request
        hass = SimpleNamespace(data={DATA_KEY: library}, is_stopping=False)

        async def gateway(actor, payload, admission):
            operations.append(json.loads(payload)["op"])
            return await original_request(actor, payload, admission)

        async def bind(*_):
            bindings.append(True)
            return SimpleNamespace(
                check_owner=lambda _: None,
                user_id="ha_admin",
                token_id="ha_browser",
                close=lambda: closed.append(True),
            )

        async def send(command):
            return json.loads(
                await with_reviewer(
                    hass,
                    None,
                    library,
                    SimpleNamespace(active=True),
                    lambda exchange: exchange(json.dumps({"version": 2, **command})),
                    bind=bind,
                )
            )["result"]

        with patch.object(carrier, "request", gateway):
            policy = await send({"op": "policy"})
            page = await send(
                {"op": "schedules", "product": "Note", "collection": policy["collection"]}
            )
            operation = str(uuid4())
            change = dict(
                op="create",
                store_id=target,
                generation=str(page["revision"]),
                id=str(uuid4()),
                request_id=operation,
                definition=dict(
                    target_id=target,
                    local=due,
                    repeat="once",
                    message=frame_with("A").to_data(),
                    options={},
                ),
            )
            command = dict(
                op="schedule_change",
                product="Note",
                collection=page["collection"],
                change=change,
                private=False,
                confirmed=False,
            )
            with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
                await send(command | {"collection": str(uuid4())})
            result = await send(command)
            original = await send(
                dict(
                    op="schedule_original",
                    product="Note",
                    store_id=target,
                    operation=operation,
                    collection=page["collection"],
                )
            )
            self.assertEqual(result["receipt"], original["receipt"])
        self.assertEqual(bindings, [True] * 5)
        self.assertEqual(closed, bindings)
        self.assertEqual(
            operations,
            ["policy", "schedules", "schedule_change", "schedule_change", "schedule_original"],
        )

    async def test_manual_publish_reads_shared_policy_without_ledger_refresh_and_retires_approval(
        self,
    ):
        current = await self.send("admin", "quiet_hours")
        quiet = current["quiet_hours"]
        quiet["enabled"] = True
        for day in quiet["days"]:
            day.update(enabled=True, start_minute=0, end_minute=1439)
        saved = await self.send(
            "admin",
            "quiet_hours_update",
            collection=current["collection"],
            operation=str(uuid4()),
            revision=current["revision"],
            quiet_hours=quiet,
        )
        self.assertFalse((await self.worker(self.store.snapshot))["quiet"]["enabled"])
        with self.assertRaisesRegex(ScheduleError, "quiet_hours"):
            await self.library.scheduler.publication_guard("synthetic")
        approved_guard = await self.library.scheduler.publication_guard("synthetic", override=True)
        approved_guard()
        quiet["enabled"] = False
        await self.send(
            "admin",
            "quiet_hours_update",
            collection=current["collection"],
            operation=str(uuid4()),
            revision=saved["revision"],
            quiet_hours=quiet,
        )
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            approved_guard()
        (await self.library.scheduler.publication_guard("synthetic"))()
        self.assertEqual(self.sends, [])

    async def test_manual_shared_policy_is_used_before_connected_executor_is_attached(self):
        connected = self.library.connected_schedules
        self.library.connected_schedules = None
        self.library.service.connected_schedules = None
        runtime = ScheduleRuntime(
            self.library.service,
            lambda _identity: self.target,
            lambda: "UTC",
            clock=lambda: self.now,
            shared_settings=lambda: self.library.shared_settings,
        )
        try:
            guard = await runtime.publication_guard("synthetic")
            guard()
            self.library.shared_settings.host.execution_epoch += 1
            with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
                guard()
            self.assertEqual(self.sends, [])
        finally:
            await runtime.close()
            self.library.connected_schedules = connected
            self.library.service.connected_schedules = connected

    async def create(self, actor="alice", *, private=False, confirmed=False):
        state = await self.worker(self.store.snapshot)
        self.change = request(state, id=str(uuid4()), definition=definition(target=BOARD))
        self.snapshot = await self.send(
            actor,
            "schedule_change",
            change=self.change,
            private=private,
            confirmed=confirmed,
        )
        return self.change["id"]

    async def test_private_retime_admits_admin_and_controller_without_payload_access(self):
        identity = await self.create(private=True)
        original = (await self.worker(self.store.snapshot))["entries"][0]
        for actor, local in (("admin", "2026-11-07T10:00"), ("controller", "2026-11-07T11:00")):
            page = await self.send(actor, "schedules", timing_edits=1)
            row = page["entries"][0]
            self.assertTrue(row["can_retime"])
            self.assertTrue(row["redacted"])
            self.assertNotIn("message", row)
            policy = await self.send(actor, "policy")
            args = dict(
                id=identity,
                revision=str(row["revision"]),
                store_id=page["store_id"],
                generation=page["generation"],
                operation=str(uuid4()),
                policy_revision=policy["policy_revision"],
                target_id=BOARD,
                local=local,
                repeat="weekly",
                confirmed=False,
            )
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                await self.send("bob", "schedule_retime", **args)
            with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
                await self.send(actor, "schedule_retime", **args, message=original["message"])
            result = await self.send(actor, "schedule_retime", **args)
            self.assertTrue(result["entries"][0]["redacted"])
            self.assertNotIn("message", result["entries"][0])
            updated = (await self.worker(self.store.snapshot))["entries"][0]
            self.assertEqual(updated["local"], local)
            for key in ("message", "options", "ownership"):
                self.assertEqual(updated[key], original[key])

    async def test_controller_can_retime_and_cancel_another_groups_public_schedule(self):
        identity = await self.create()
        original = (await self.worker(self.store.snapshot))["entries"][0]
        page = await self.send("controller", "schedules", timing_edits=1)
        row = page["entries"][0]
        self.assertTrue(row["can_retime"])
        self.assertTrue(row["can_cancel"])
        self.assertFalse(row["can_edit"])
        admin = await self.send("admin", "schedules", timing_edits=1)
        self.assertNotIn("can_retime", admin["entries"][0])
        policy = await self.send("controller", "policy")
        args = dict(
            id=identity,
            revision=str(row["revision"]),
            store_id=page["store_id"],
            generation=page["generation"],
            operation=str(uuid4()),
            policy_revision=policy["policy_revision"],
            target_id=BOARD,
            local="2026-11-07T11:00",
            repeat="weekly",
            confirmed=False,
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("admin", "schedule_retime", **args)
        await self.send("controller", "schedule_retime", **args)
        state = await self.worker(self.store.snapshot)
        updated = state["entries"][0]
        self.assertEqual(updated["local"], args["local"])
        for key in ("message", "options", "ownership"):
            self.assertEqual(updated[key], original[key])
        result = await self.send(
            "controller",
            "schedule_change",
            change=request(state, "delete", id=identity, confirm=True),
            private=False,
            confirmed=True,
        )
        self.assertEqual(result["entries"], [])
        self.assertEqual(self.sends, [])

    async def test_single_board_schedule_keeps_saver_after_deleting_the_source(self):
        from custom_components.vestahome.publication_author import computer_actor
        from custom_components.vestahome.publication_scope import PUBLICATION_SCOPE

        source = await self.worker(partial(ConnectedLibraryFixture.create, self, "alice"))
        state = await self.worker(self.store.snapshot)
        change = request(state, id=str(uuid4()), definition=definition(target=BOARD))
        page = await self.send(
            "bob",
            "schedule_change",
            change=change,
            private=False,
            confirmed=False,
            source_id=source["id"],
        )
        self.assertEqual(page["entries"][0]["last_saver"], source["last_saver"])
        await self.worker(partial(self.execute, "alice", "delete", self.item_arguments(source)))
        savers = []

        async def capture():
            savers.append(tuple(PUBLICATION_SCOPE.get().saver))

        self.before_send = capture
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        self.assertEqual(savers, [(computer_actor("alice"), source["captured_utc"])])

    async def test_missing_ledger_reads_create_nothing_and_controller_explicitly_activates_once(
        self,
    ):
        self.store = ScheduleStore(self.directory / "fresh-schedule.sqlite3")
        self.library.service._schedules = self.store
        before = await self.send("controller", "schedules")
        self.assertEqual(before["state"], "uninitialized")
        self.assertTrue(before["can_initialize"])
        self.assertIsNone(before["store_id"])
        self.assertFalse(self.store.path.exists())
        self.assertFalse(self.store.marker.exists())
        user = await self.send("alice", "schedules")
        self.assertFalse(user["can_initialize"])
        args = dict(confirmed=True, store_id=None, generation=None)
        with self.assertRaisesRegex((ScheduleError, LibraryError), "connected_unauthorized"):
            await self.send("alice", "schedule_initialize", **args)
        page = await self.send("controller", "schedule_initialize", **args)
        self.assertEqual(page["entries"], [])
        stored = await self.worker(self.store.snapshot)
        self.assertEqual(stored["connected"]["executor"], page["executor"])
        self.assertEqual(stored["receipts"], [])
        with self.assertRaisesRegex((ScheduleError, LibraryError), "stale_schedules"):
            await self.send("controller", "schedule_initialize", **args)
        self.assertEqual(await self.worker(self.store.snapshot), stored)
        self.assertEqual(self.sends, [])

    async def test_reviewed_empty_generation_cannot_reset_existing_jobs_or_receipts(self):
        self.store = ScheduleStore(self.directory / "legacy-schedule.sqlite3")
        self.library.service._schedules = self.store
        state = await self.worker(self.store.initialize)
        before = await self.send("controller", "schedules")
        identity = str(uuid4())
        await self.worker(
            partial(
                self.store.mutate,
                request(state, id=identity, definition=definition()),
                self.now,
                "UTC",
            )
        )
        args = dict(confirmed=True, store_id=before["store_id"], generation=before["generation"])
        with self.assertRaisesRegex((ScheduleError, LibraryError), "stale_schedules"):
            await self.send("controller", "schedule_initialize", **args)
        for remove in (False, True):
            state = await self.worker(self.store.snapshot)
            if remove:
                state = await self.worker(
                    partial(
                        self.store.mutate,
                        request(state, "delete", id=identity, confirm=True),
                        self.now,
                        "UTC",
                    )
                )
            held = await self.send("controller", "schedules")
            self.assertTrue(held["has_existing_data"])
            self.assertFalse(held["can_initialize"])
            self.assertNotIn("entries", held)
            with self.assertRaisesRegex((ScheduleError, LibraryError), "schedule_handoff_required"):
                await self.send(
                    "controller",
                    "schedule_initialize",
                    confirmed=True,
                    store_id=held["store_id"],
                    generation=held["generation"],
                )
            self.assertEqual(await self.worker(self.store.snapshot), state)

    async def test_cancelled_fresh_commit_keeps_partial_files_held_instead_of_reinitializing(self):
        from custom_components.vestahome.gateway_commit_fence import CommitFence

        self.store = ScheduleStore(self.directory / "partial-schedule.sqlite3")
        self.library.service._schedules = self.store
        recheck = CommitFence._check_on_loop

        def changed(fence):
            self.library.shared_settings.host.execution_epoch += 1
            recheck(fence)

        with patch.object(CommitFence, "_check_on_loop", changed):
            with self.assertRaisesRegex((ScheduleError, LibraryError), "connected_policy_changed"):
                await self.send(
                    "controller",
                    "schedule_initialize",
                    confirmed=True,
                    store_id=None,
                    generation=None,
                )
        self.assertTrue(self.store.path.exists())
        self.assertTrue(self.store.marker.exists())
        retained = await self.worker(self.store.path.read_bytes)
        with self.assertRaises((ScheduleError, LibraryError)):
            await self.send("controller", "schedules")
        with self.assertRaises((ScheduleError, LibraryError)):
            await self.send(
                "controller", "schedule_initialize", confirmed=True, store_id=None, generation=None
            )
        self.assertEqual(await self.worker(self.store.path.read_bytes), retained)
        self.assertEqual(self.sends, [])

    async def test_settings_change_during_loop_commit_recheck_rolls_back_schedule_write(self):
        from custom_components.vestahome.gateway_commit_fence import CommitFence

        before = await self.worker(self.store.snapshot)
        recheck = CommitFence._check_on_loop

        def changed(fence):
            self.library.shared_settings.host.execution_epoch += 1
            recheck(fence)

        with patch.object(CommitFence, "_check_on_loop", changed):
            with self.assertRaisesRegex((ScheduleError, LibraryError), "connected_policy_changed"):
                await self.create()
        after = await self.worker(self.store.snapshot)
        self.assertEqual(after, before)
        self.assertEqual(self.sends, [])

    async def test_both_schedule_reads_reject_a_policy_changed_while_loading_quiet_hours(self):
        self.install_virtual_note()
        participant = self.library.shared_settings.host
        read = participant.read

        async def read_then_retire(admission):
            snapshot = await read(admission)
            participant.execution_epoch += 1
            return snapshot

        with patch.object(participant, "read", read_then_retire):
            for product in ("Flagship", "Note"):
                fields = {"product": "Note"} if product == "Note" else {}
                with (
                    self.subTest(product=product),
                    self.assertRaisesRegex(
                        (ScheduleError, LibraryError), "connected_policy_changed"
                    ),
                ):
                    await self.send("alice", "schedules", **fields)
        self.assertEqual(self.sends, [])

    async def test_virtual_note_schedule_preview_reports_policy_loss_at_reply(self):
        note = self.install_virtual_note()
        participant = self.library.shared_settings.host

        async def preview_then_retire(*_):
            participant.execution_epoch += 1
            return {"frame": frame_with("A").to_data()}

        with (
            patch.object(note, "schedule_preview", preview_then_retire),
            self.assertRaisesRegex(ScheduleError, "connected_policy_changed"),
        ):
            await self.send(
                "alice", "schedule_get", product="Note", generation="0", id=str(uuid4())
            )
        self.assertEqual(self.sends, [])

    async def test_private_placeholder_own_payload_and_actor_bound_original(self):
        identity = await self.create(private=True)
        for actor in ("bob", "owner", "admin", "controller"):
            row = (await self.send(actor, "schedules"))["entries"][0]
            self.assertTrue(row["redacted"])
            self.assertTrue(row["private"])
            self.assertIsNone(row["creator_computer"])
            self.assertIsNone(row["author"])
            self.assertIsNone(row["author_accent"])
            self.assertEqual(row["reason"], "")
            self.assertFalse(row["can_edit"])
            self.assertEqual(row["can_cancel"], actor in ("admin", "controller"))
            value = await self.send(
                actor, "schedule_get", id=identity, generation=self.snapshot["generation"]
            )
            self.assertNotIn("message", value["entry"])
        own = await self.send(
            "alice", "schedule_get", id=identity, generation=self.snapshot["generation"]
        )
        self.assertIn("message", own["entry"])
        args = dict(store_id=self.change["store_id"], operation=self.change["request_id"])
        with patch.object(self.library, "shared_settings", None):
            self.assertEqual(
                (await self.send("alice", "schedule_original", **args))["outcome"], "committed"
            )
            with self.assertRaisesRegex((ScheduleError, LibraryError), "connected_unauthorized"):
                await self.send("bob", "schedule_original", **args)
        self.assertEqual(self.sends, [])

    async def test_peer_cancel_is_admin_only_and_legacy_writes_are_closed(self):
        identity = await self.create()
        state = await self.worker(self.store.snapshot)
        change = request(state, "delete", id=identity, confirm=True)
        for actor in ("bob", "owner"):
            with self.assertRaisesRegex((ScheduleError, LibraryError), "connected_unauthorized"):
                await self.send(
                    actor, "schedule_change", change=change, private=False, confirmed=True
                )
        with self.assertRaisesRegex(ScheduleError, "connected_policy_required"):
            await self.worker(
                partial(dispatch, self.store, json.dumps(change), "UTC", now=self.now)
            )
        await self.send("admin", "schedule_change", change=change, private=False, confirmed=True)
        self.assertEqual((await self.send("alice", "schedules"))["entries"], [])

    async def test_batch_cancel_checks_every_row_and_returns_one_original_receipt(self):
        await self.create()
        state = await self.worker(self.store.snapshot)
        fields = definition(target=BOARD)
        fields["local"] = "2026-11-07T11:00"
        await self.send(
            "bob",
            "schedule_change",
            change=request(state, id=str(uuid4()), definition=fields),
            private=True,
            confirmed=False,
        )
        state = await self.worker(self.store.snapshot)
        targets = [{key: row[key] for key in ("id", "revision")} for row in state["entries"]]
        change = request(state, "delete_selected", entries=targets, confirm=True)
        args = dict(change=change, private=False, confirmed=True)
        with self.assertRaisesRegex((ScheduleError, LibraryError), "connected_unauthorized"):
            await self.send("alice", "schedule_change", **args)
        targets[1]["revision"] += 1
        with self.assertRaisesRegex((ScheduleError, LibraryError), "stale_schedules"):
            await self.send("admin", "schedule_change", **args)
        self.assertEqual(await self.worker(self.store.snapshot), state)
        targets[1]["revision"] -= 1
        receipt = await self.send("admin", "schedule_change", **args)
        self.assertEqual(receipt["operation_id"], change["request_id"])
        self.assertEqual(
            await self.send(
                "admin",
                "schedule_original",
                store_id=state["store_id"],
                operation=change["request_id"],
            ),
            receipt,
        )
        after = await self.worker(self.store.snapshot)
        self.assertEqual(after["generation"], state["generation"] + 1)
        self.assertEqual(len(after["receipts"]), len(state["receipts"]) + 1)
        self.assertEqual(after["entries"], [])

    async def enable_quiet(self):
        before = await self.send("admin", "quiet_hours")
        quiet = before["quiet_hours"]
        quiet["enabled"] = True
        for day in quiet["days"]:
            day.update(start_minute=0, end_minute=1439)
        await self.send(
            "admin",
            "quiet_hours_update",
            collection=before["collection"],
            operation=str(uuid4()),
            revision=before["revision"],
            quiet_hours=quiet,
        )

    async def test_blocked_window_approval_is_admin_only_and_executes_once(self):
        await self.enable_quiet()
        for actor in ("alice", "owner"):
            with self.assertRaisesRegex((ScheduleError, LibraryError), "quiet_hours"):
                await self.create(actor, confirmed=True)
        with self.assertRaisesRegex(
            (ScheduleError, LibraryError), "connected_confirmation_required"
        ):
            await self.create("admin")
        await self.create("admin", confirmed=True)
        row = self.snapshot["entries"][0]
        self.assertTrue(row["quiet_conflict"])
        self.assertTrue(row["quiet_approved"])
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_revoked_creator_is_held_before_claim_and_controller_can_reauthorize_blindly(
        self,
    ):
        identity = await self.create(private=True)

        def revoke():
            value = self.roles.read()
            self.roles.change(
                value["revision"],
                lambda row: row["computers"]["alice"].update(approved=False),
                live,
            )

        await self.worker(revoke)
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])
        state = await self.worker(self.store.snapshot)
        self.assertEqual(state["entries"][0]["state"], "active")
        await self.send(
            "controller",
            "schedule_reauthorize",
            id=identity,
            generation=str(state["generation"]),
            operation=str(uuid4()),
            confirmed=True,
        )
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_policy_change_after_claim_prevents_dispatch_and_uncertain_never_replays(self):
        await self.create()
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)

        async def invalidate():
            self.roles.execution_epoch += 1

        self.before_send = invalidate
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])
        state = await self.worker(self.store.snapshot)
        self.assertNotEqual(state["entries"][0]["state"], "active")
        self.before_send = None
        self.now = NOW
        await self.create()
        self.uncertain = True
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_display_changes_after_claim_do_not_interrupt_or_replay_execution(self):
        await self.send(
            "alice",
            "customization_initialize",
            operation=str(uuid4()),
            profile=dict(name="Alex", accent="#F59E0B", preview="Realistic"),
        )
        await self.create()
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        epoch = self.roles.execution_epoch

        async def customize():
            await self.send(
                "alice", "customization_update", operation=str(uuid4()), field="name", value="Sam"
            )
            await self.send(
                "alice",
                "customization_update",
                operation=str(uuid4()),
                field="accent",
                value="#A855F7",
            )

        self.before_send = customize
        await self.library.scheduler.tick()
        self.before_send = None
        await self.library.scheduler.tick()
        self.assertEqual(epoch, self.roles.execution_epoch)
        self.assertEqual(len(self.sends), 1)

    async def test_restore_hold_prevents_claim_and_detached_executor_never_fails_over(self):
        await self.create()
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.worker(
            lambda: (self.directory / RESTORE_HOLD).write_text("review", encoding="utf-8")
        )
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])
        self.library.service.connected_schedules = None
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])

    async def test_linked_computers_share_private_schedule_and_replacement_requires_reauthorization(
        self,
    ):
        identity = await self.create(private=True)
        before = (await self.worker(self.store.snapshot))["entries"][0]["ownership"]
        for kind in ("link", "replace"):
            review = await self.send(
                "controller", "computer_review", kind=kind, source="alice", target="bob"
            )
            await self.send(
                "controller",
                "computer_commit",
                operation=str(uuid4()),
                review=review,
                confirmed=True,
            )
            own = await self.send(
                "bob", "schedule_get", id=identity, generation=self.snapshot["generation"]
            )
            self.assertFalse(own["entry"]["redacted"])
        after = (await self.worker(self.store.snapshot))["entries"][0]["ownership"]
        self.assertEqual(before, after)
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])
        await self.send(
            "bob",
            "schedule_reauthorize",
            id=identity,
            generation=self.snapshot["generation"],
            operation=str(uuid4()),
            confirmed=True,
        )
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_coherent_participants_refuse_omitted_authority_and_orphan_creators(self):
        from custom_components.vestahome.domain.connected_scheduling import validate_participants

        await self.create()
        value = await self.worker(self.store.snapshot)
        roles = await self.worker(self.roles.read)
        args = (value, self.snapshot["collection"], (b"synthetic", ()), json.dumps(roles))
        validate_participants(*args)
        for settings, authority in ((None, args[3]), (args[2], None)):
            with self.assertRaisesRegex(ScheduleError, "connected_schedule_backup_mismatch"):
                validate_participants(value, args[1], settings, authority)
        value["entries"][0]["ownership"]["creator"] = "missing_computer"
        with self.assertRaisesRegex(ScheduleError, "connected_schedule_backup_mismatch"):
            validate_participants(*args)
