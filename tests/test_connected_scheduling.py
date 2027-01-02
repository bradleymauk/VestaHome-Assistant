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
from custom_components.vestahome.gateway_commit_fence import CommitFence
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.schedule_wire import dispatch
from custom_components.vestahome.shared_settings_host import SharedSettingsHost
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests import role_fixture
from tests.catalog_fixture import catalog_installation
from tests.schedule_due_fixture import review_due, target_change
from tests.test_connected_library import ConnectedLibraryFixture, live
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_native_ha_features import NativeDeviceFixture
from tests.test_note_playground import MemoryStore, frame_with
from tests.test_scheduling import NOW, definition, request
from tests.test_shared_settings import BOARD, BOARDS, ZONES, initial, profile_state


class ConnectedScheduleTests(
    ConnectedLibraryFixture, NativeDeviceFixture, unittest.IsolatedAsyncioTestCase
):
    loop_factory = PollingWorkerLoop

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def asyncSetUp(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.store = ScheduleStore(self.directory / "publication.sqlite3")
        await self.worker(self.store.initialize)
        self.library = LibraryHost(
            catalog_installation(self.repository.database._path),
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

    async def test_installation_list_is_one_controller_projection_with_distinct_journals(self):
        note = self.install_virtual_note()
        page = await target_change(
            note,
            0,
            "create",
            NOW,
            local="2035-01-01T08:00",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("Heart"),
        )
        journals = await self.send("controller", "schedules", installation=True, timing_edits=1)
        self.assertEqual(journals["installation"]["store_id"], self.snapshot["store_id"])
        self.assertEqual(journals["target"]["store_id"], VIRTUAL_NOTE_SCHEDULE_STORE_ID)
        self.assertEqual(journals["target"]["entries"][0]["id"], page["entries"][0]["id"])
        self.assertNotIn("message", journals["target"]["entries"][0])
        with self.assertRaisesRegex(ScheduleError, "connected_unauthorized"):
            await self.send("alice", "schedules", installation=True)
        for extra in (dict(product="Note"), dict(snapshot_tag=None)):
            with self.assertRaisesRegex(LibraryError, "invalid_operation"):
                await self.send("controller", "schedules", installation=True, **extra)

    async def test_replaced_playground_cannot_inherit_a_reviewed_destination(self):
        from custom_components.vestahome.execution_targets import review_schedule_write

        owner = self.install_virtual_note()
        schedules = self.library.connected_schedules
        policy = await schedules.policy(live)
        identity = VIRTUAL_NOTE_SCHEDULE_STORE_ID
        granted = await review_schedule_write(self.library, identity, roster=policy.roster)
        self.assertIs(granted.coordinator, owner)
        replacement = self.install_virtual_note()
        self.assertEqual(replacement.visibility_epoch, owner.visibility_epoch)
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            granted.check_schedule_write()
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            await review_schedule_write(self.library, identity, roster=policy.roster)
        self.assertFalse(await schedules.note_rotation_available(policy.roster, self.fail))
        fresh = await schedules.policy(live)
        reviewed = await review_schedule_write(self.library, identity, roster=fresh.roster)
        self.assertIs(reviewed.coordinator, replacement)
        self.assertEqual((await self.worker(self.store.snapshot))["entries"], [])
        self.assertEqual(self.sends, [])

    async def test_busy_attempts_do_not_skip_a_flagship_occurrence_that_later_publishes(self):
        from custom_components.vestahome.errors import OperationBusy

        target = await self.use_virtual_flagship()
        events = await self.schedule_events(self.target)
        await self.create(target=target)
        self.now += timedelta(minutes=1)
        scheduler = self.library.scheduler
        with patch.object(self.target, "async_publish", side_effect=OperationBusy):
            for _ in range(2):
                await scheduler.tick()
                (row,) = (await self.worker(self.store.snapshot))["entries"]
                self.assertEqual((row["state"], row["reason"]), ("active", ""))
        await scheduler.tick()
        await scheduler.tick()
        self.assertEqual(events.triggers, [])
        self.assertEqual(events.records, [])
        self.assertEqual(
            events.attempts, ["vestahome_publish_blocked"] * 2 + ["vestahome_published"]
        )
        self.assertEqual(
            (await self.worker(ScheduleStore(self.store.path).snapshot))["entries"], []
        )
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        self.assertEqual(len((await self.library.service.async_history_metadata())[1]), 1)

    async def test_virtual_flagship_schedule_settles_with_current_history_and_receipt(self):
        await self.check_virtual_flagship_schedule_commit("_after_commit", committed=True)

    async def test_virtual_flagship_schedule_rolls_back_current_and_history_before_commit(self):
        await self.check_virtual_flagship_schedule_commit("_before_commit", committed=False)

    async def test_one_due_plan_covers_both_products_and_both_target_kinds(self):
        from custom_components.vestahome.domain.assistant_playground import (
            VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.scheduling import plan_due_slots
        from custom_components.vestahome.history_installation import HistoryInstallation
        from tests.test_connected_playground_publication import playground_type

        history = HistoryInstallation(self.directory / "mixed.sqlite3")
        store = ScheduleStore(history._store._path, history=history)
        await self.worker(store.initialize)
        self.library.service._history = history
        self.library.service._schedules = store
        self.library.service.connected_schedules = None
        repository = await self.worker(lambda: history.repository)
        adapter = NoteHistoryStore(repository, store, execute=self.worker)
        await self.worker(adapter.initialize_note_target)
        skipped = []

        def observe(kind, **details):
            if kind == "schedule_skipped":
                skipped.append(details["reason"])

        note = NotePlayground(adapter, activity=observe)
        host = SimpleNamespace(note_playground=note, connected_library=None)
        flagship = playground_type()(self.library, target_id="virtual")
        await flagship.async_start()
        self.addAsyncCleanup(flagship.async_shutdown)

        async def publish(message, *, admission):
            admission()
            self.sends.append(message)

        targets = {"virtual": flagship}
        for product in ("Note", "Flagship"):
            targets[product] = SimpleNamespace(
                product=product, closed=False, virtual=False, async_publish=publish
            )
        for minute in (1, 2, 3):
            local = f"2026-10-19T12:0{minute}"
            for target in targets:
                frame = frame_with("B") if target == "Note" else LogicalMessage.blank()
                state = await self.worker(store.snapshot)
                change = request(
                    state,
                    id=str(uuid4()),
                    definition=definition(local, target=target) | {"message": encode(frame)},
                )
                await self.worker(partial(store.mutate, change, NOW, "UTC"))
            await target_change(
                note,
                (await note.schedules())["revision"],
                "create",
                NOW,
                local=local,
                repeat="once",
                timezone="UTC",
                proposed=frame_with("A"),
            )

        self.now = NOW + timedelta(minutes=2)
        runtime = ScheduleRuntime(
            self.library.service,
            targets.get,
            lambda: "UTC",
            clock=lambda: self.now,
            owner=host,
        )
        self.addAsyncCleanup(runtime.close)
        with patch(
            "custom_components.vestahome.schedule_due.plan_due_slots", wraps=plan_due_slots
        ) as planner:
            await runtime.tick()
            # The observation and planner are shared. Each target can progress
            # independently, with all of its collision candidates in one call.
            self.assertEqual({call.args[1] for call in planner.call_args_list}, {self.now})
            self.assertCountEqual(
                [[row["target_id"] for row in call.args[0]] for call in planner.call_args_list],
                [[target] * 3 for target in (*targets, VIRTUAL_NOTE_PLAYBACK_TARGET_ID)],
            )
        self.assertCountEqual(self.sends, [frame_with("B"), LogicalMessage.blank()])
        self.assertEqual((await note.read())[0], frame_with("A"))
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)

        self.now += timedelta(minutes=1)
        read = store.read_due

        def delay(*args, **kwargs):
            result = read(*args, **kwargs)
            self.now += timedelta(seconds=61)
            return result

        with patch.object(store, "read_due", delay):
            await runtime.tick()
        await runtime.tick()
        reopened = await self.worker(ScheduleStore(store.path).snapshot)
        self.assertEqual([row["state"] for row in reopened["note_entries"]], ["missed"] * 2)
        for rows in (reopened["note_entries"], (await note.schedules())["entries"]):
            self.assertCountEqual([row["reason"] for row in rows], ["startup_overdue", "late"])
        self.assertCountEqual(skipped, ["startup_overdue", "late"])
        self.assertCountEqual(
            [row["reason"] for row in reopened["entries"]], ["startup_overdue", "late"] * 3
        )
        self.assertEqual(len(self.sends), 2)
        self.assertEqual(sum(isinstance(frame, NoteMessage) for frame in self.sends), 1)
        self.assertEqual(len((await self.library.service.async_history_metadata())[1]), 2)

    async def test_native_virtual_flagship_schedule_retains_original_after_lost_commit_reply(self):
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.publication_activity import PublicationActivity, _page
        from tests.test_connected_playground_publication import playground_type

        history_path = self.directory / "native-schedule-publication.sqlite3"
        history = HistoryInstallation(history_path)
        store = ScheduleStore(history_path, history=history)
        await self.worker(store.initialize)
        self.library.service._history = history
        target = playground_type()(self.library, target_id="synthetic")
        await target.async_start()
        self.addAsyncCleanup(target.async_shutdown)
        identity = str(uuid4())
        snapshot = await self.worker(store.snapshot)
        create = request(snapshot, id=identity, definition=definition(repeat="daily"))
        created = json.loads(
            await self.worker(partial(dispatch, store, json.dumps(create), "UTC", now=self.now))
        )
        publish = request(
            created,
            "publish_now",
            id=identity,
            revision=created["entries"][0]["revision"],
            override_quiet=False,
            confirm=True,
        )
        runtime = ScheduleRuntime(
            self.library.service,
            lambda native: target if native == "synthetic" else None,
            lambda: "UTC",
            clock=lambda: self.now,
        )
        self.addAsyncCleanup(runtime.close)
        delivery = target.async_publish
        event = PublicationActivity(
            str(uuid4()), "synthetic", False, "manual", self.now.isoformat()
        )
        activity = SimpleNamespace(capture=lambda *args, **kwargs: event)
        before_publish = []

        async def observe_before_publish(*args, **kwargs):
            state = await self.worker(store.snapshot)
            before_publish.append(state)
            return await delivery(*args, **kwargs)

        with (
            patch.object(self.library.service, "connected_schedules", None),
            patch.object(self.library.service, "_schedules", store),
            patch.object(self.library.service, "publication_activity", activity, create=True),
            patch.object(target, "async_publish", observe_before_publish),
            patch.object(HistoryRepository, "_after_commit", side_effect=OSError),
        ):
            outcome = json.loads(await runtime.manual(json.dumps(publish)))
            recovered = json.loads(await runtime.manual(json.dumps(publish)))
        self.assertEqual(outcome["publication_outcome"], "published")
        self.assertEqual(recovered["publication_outcome"], "published")
        self.assertEqual(len(before_publish), 1)
        self.assertEqual(before_publish[0]["entries"][0]["state"], "active")
        self.assertEqual(
            [receipt["id"] for receipt in before_publish[0]["receipts"]], [create["request_id"]]
        )
        reopened = await self.worker(ScheduleStore(store.path).snapshot)
        self.assertEqual(reopened["entries"][0]["local"], "2026-10-20T12:01")
        self.assertEqual(reopened["entries"][0]["state"], "active")
        retained = [row for row in reopened["receipts"] if row["id"] == publish["request_id"]]
        self.assertEqual([row["outcome"] for row in retained], ["published"])
        self.assertEqual((await self.library.service.async_get_playground()).revision, 1)
        self.assertEqual(len((await self.library.service.async_history_metadata())[1]), 1)
        self.assertEqual(
            await self.worker(lambda: history.repository._run(partial(_page, after=0))),
            [(1, event)],
        )

    async def use_virtual_flagship(self):
        from custom_components.vestahome.domain.assistant_playground import (
            assistant_playground_identity,
        )
        from custom_components.vestahome.history_installation import HistoryInstallation
        from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
        from tests.test_connected_playground_publication import playground_type

        history = HistoryInstallation(self.store.path)
        self.library.service._history = history
        await self.worker(history.validate_startup)
        target = playground_type()(self.library, target_id="synthetic")
        await target.async_start()
        self.addAsyncCleanup(target.async_shutdown)
        settings = self.library.shared_settings.host.store
        descriptor = AssistantPlaygroundTarget(
            assistant_playground_identity(settings.context[0]), "synthetic", "Heart"
        )
        self.binding = BoardBindings({}, frozenset())
        self.target = target
        self.library.assistant_playground = lambda: descriptor
        return descriptor.identity

    async def check_virtual_flagship_schedule_commit(self, fault, *, committed):
        target = await self.use_virtual_flagship()
        identity = str(uuid4())
        created = await self.send(
            "alice",
            "schedule_change",
            private=False,
            confirmed=False,
            change=request(self.snapshot, id=identity, definition=definition(target=target)),
        )
        publish = request(
            created,
            "publish_now",
            id=identity,
            revision=created["entries"][0]["revision"],
            override_quiet=False,
            confirm=True,
        )
        with (
            patch.object(HistoryRepository, fault, side_effect=OSError),
            patch.object(self.store, "read_snapshot", wraps=self.store.read_snapshot) as read,
            patch(
                "custom_components.vestahome.schedule_runtime.encode", side_effect=AssertionError
            ),
        ):
            response = await self.send(
                "alice", "schedule_change", change=publish, private=False, confirmed=False
            )
        self.assertEqual(
            [call.kwargs for call in read.call_args_list if call.kwargs],
            [{"entry": identity}, {"entries": True, "original": publish["request_id"]}],
        )
        self.assertNotIn("receipts", response)
        self.assertEqual(response["store_id"], created["store_id"])
        original = await self.send(
            "alice",
            "schedule_original",
            store_id=publish["store_id"],
            operation=publish["request_id"],
        )
        self.assertEqual(original["outcome"], "published" if committed else "failed")
        self.assertEqual(
            (await self.library.service.async_get_playground()).revision, int(committed)
        )
        self.assertEqual(
            len((await self.library.service.async_history_metadata())[1]), int(committed)
        )
        reopened = self.library.service._schedules = ScheduleStore(self.store.path)
        settled = await self.worker(reopened.snapshot)
        self.assertEqual(
            [row["state"] for row in settled["entries"]], [] if committed else ["missed"]
        )
        await self.library.scheduler.tick()
        self.assertEqual(
            (await self.library.service.async_get_playground()).revision, int(committed)
        )
        self.assertEqual(
            await self.send(
                "alice",
                "schedule_original",
                store_id=publish["store_id"],
                operation=publish["request_id"],
            ),
            original,
        )

    async def test_controller_note_rechecks_zone_before_delivery_and_after_edit(self):
        await self.check_note_zone_review("controller")

    async def test_group_note_rechecks_zone_before_delivery_and_after_private_retime(self):
        await self.check_note_zone_review("alice")

    async def check_note_zone_review(self, actor):
        from datetime import timezone

        from custom_components.vestahome.domain.scheduling import instant

        self.enterContext(
            patch(
                "custom_components.vestahome.domain.scheduling.ZoneInfo",
                return_value=timezone(timedelta(hours=-5)),
            )
        )
        history = await self.worker(lambda: self.store.history.repository)
        store = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(store.initialize_note_target)
        note = self.library.note_playground = NotePlayground(store)
        target = VIRTUAL_NOTE_SCHEDULE_STORE_ID
        due = (datetime.now(UTC) + timedelta(days=2)).replace(
            hour=12, minute=0, second=0, microsecond=0
        )
        row = dict(id=str(uuid4()), store_id=target)
        fields = dict(
            target_id=target,
            local=due.strftime("%Y-%m-%dT%H:%M"),
            repeat="daily",
            message=frame_with("Z").to_data(),
            options={},
        )

        async def change(op, generation, **details):
            return await self.send(
                actor,
                "schedule_change",
                product="Note",
                private=actor == "alice" and op == "create",
                confirmed=False,
                change=dict(
                    **row, op=op, generation=generation, request_id=str(uuid4()), **details
                ),
            )

        await change("create", "0", definition=fields)
        policy = await self.send("admin", "quiet_hours")
        zone = "America/New_York"
        await self.send(
            "admin",
            "quiet_hours_update",
            collection=policy["collection"],
            operation=str(uuid4()),
            revision=policy["revision"],
            quiet_hours=policy["quiet_hours"] | {"time_zone": zone},
        )
        review = self.library.connected_library.schedule_requests.review_virtual_note_execution
        before = await note.snapshot()
        await review_due(note, due, review_owned=review)
        self.assertEqual((await note.snapshot())["frame"], before["frame"])
        self.assertEqual(len((await self.worker(history.list_metadata))[1]), 0)
        paused = await self.send(actor, "schedules", product="Note")
        self.assertEqual(paused["entries"][0]["state"], "paused")
        generation = paused["generation"]
        with self.assertRaisesRegex(LibraryError, "schedule_zone_review_required"):
            await change("resume", generation, revision=int(generation))
        if actor == "controller":
            edited = await change("edit", generation, definition=fields)
        else:
            edited = await self.send(
                "admin",
                "schedule_retime",
                **row,
                product="Note",
                target_id=target,
                generation=generation,
                revision=generation,
                policy_revision=(await self.send("admin", "policy"))["policy_revision"],
                operation=str(uuid4()),
                local=fields["local"],
                repeat="daily",
                confirmed=False,
            )
            self.assertTrue(edited["entries"][0]["redacted"])
        self.assertEqual(edited["entries"][0]["zone"], zone)
        generation = edited["generation"]
        resumed = await change("resume", generation, revision=int(generation))
        self.assertEqual(resumed["entries"][0]["state"], "active")
        self.assertEqual(resumed["entries"][0]["private"], actor == "alice")
        when = instant(fields["local"], zone)
        self.assertEqual(when, due + timedelta(hours=5))
        await review_due(note, due, review_owned=review)
        self.assertEqual(len((await self.worker(history.list_metadata))[1]), 0)
        await review_due(note, when, review_owned=review)
        reopened = NotePlayground(NoteHistoryStore(history, self.store, execute=self.worker))
        self.library.note_playground = reopened
        await review_due(reopened, when, review_owned=review)
        self.assertEqual((await reopened.snapshot())["frame"], fields["message"])
        self.assertEqual(len((await self.worker(history.list_metadata))[1]), 1)
        (next_row,) = (await self.send(actor, "schedules", product="Note"))["entries"]
        self.assertEqual(next_row["local"], (due + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"))

    async def test_virtual_note_quiet_approval_retime_and_due_execution(self):
        history = await self.worker(lambda: self.store.history.repository)
        adapter = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(adapter.initialize_note_target)
        note = self.library.note_playground = NotePlayground(adapter)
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
                generation=queued["generation"],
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
            generation=queued["generation"],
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
            generation=queued["generation"],
            revision=queued["generation"],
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
        with patch(
            "custom_components.vestahome.schedule_rows._decode_row",
            side_effect=AssertionError("virtual Note list loaded publication content"),
        ):
            listed = await self.send("alice", "schedules", product="Note")
            hidden = await self.send("admin", "schedules", product="Note")
        own = next(row for row in listed["entries"] if row["id"] == create["id"])
        redacted_list = next(row for row in hidden["entries"] if row["id"] == create["id"])
        self.assertTrue(own["quiet_approved"])
        self.assertEqual(redacted_list, redacted)
        exact = await self.send(
            "alice",
            "schedule_get",
            product="Note",
            generation=listed["generation"],
            id=create["id"],
        )
        self.assertEqual(exact["entry"]["frame_fingerprint"], own["frame_fingerprint"])
        self.assertEqual(exact["entry"]["message"]["frame"], frame)
        original_request = dict(product="Note", store_id=target, operation=retime["operation"])
        with patch.object(self.library, "shared_settings", None):
            original = await self.send("admin", "schedule_original", **original_request)
            self.assertIsNone(await self.send("alice", "schedule_original", **original_request))
        self.assertEqual(original["operation_id"], settled["operation_id"])
        self.assertEqual(original["committed_generation"], settled["committed_generation"])
        review = self.library.connected_library.schedule_requests.review_virtual_note_execution
        before = await note.snapshot()
        await review_due(note, blocked, review_owned=review)
        self.assertEqual((await note.snapshot())["frame"], before["frame"])
        missed = next(row for row in (await note.schedules())["entries"] if row["id"] == blocked_id)
        self.assertEqual(missed["state"], "missed")
        self.assertEqual(missed["reason"], "quiet_hours")
        await review_due(note, later, review_owned=review)
        self.assertEqual((await note.snapshot())["frame"], frame)

    async def test_virtual_note_uses_group_access_and_redacts_peer_previews(self):
        note = self.install_virtual_note()
        self.enterContext(
            patch.object(
                note,
                "_schedule_snapshot",
                side_effect=AssertionError(
                    "connected commands must never construct a native summary"
                ),
            )
        )
        note.native_name = lambda: "Office Note"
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
        self.assertEqual(created["targets"][0]["name"], "Office Note")
        note.native_name = lambda: "Renamed Note"
        for peer, can_cancel in (("bob", False), ("admin", True), ("controller", True)):
            page = await self.send(peer, "schedules", product="Note")
            self.assertEqual(page["targets"][0]["id"], target)
            self.assertEqual(page["targets"][0]["name"], "Renamed Note")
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
            "reason": "quiet_hours",
        }
        await note._store.async_save(state | {"schedules": [missed]})
        hidden = (await self.send("admin", "schedules", product="Note"))["entries"][0]
        self.assertEqual(hidden["reason"], "")
        self.assertFalse(hidden["can_retime"])
        shown = (await self.send("alice", "schedules", product="Note"))["entries"][0]
        self.assertEqual(shown["reason"], "quiet_hours")
        self.assertFalse(shown["can_edit"])
        self.assertFalse(shown["can_retime"])
        await note._store.async_save(state)
        review = await self.send(
            "controller", "computer_review", kind="link", source="alice", target="bob"
        )
        await self.send(
            "controller", "computer_commit", operation=str(uuid4()), review=review, confirmed=True
        )
        shown = await self.send("bob", "schedule_get", product="Note", generation="1", id=row)
        self.assertEqual(shown["entry"]["message"]["frame"], frame_with("A").to_data())

        async def review_execution(rows):
            return await self.library.connected_library.schedule_requests.review_virtual_note_execution(
                rows
            )

        roles = await self.worker(self.roles.read)
        await self.worker(
            partial(
                role_fixture.set_approval,
                self.roles,
                roles["revision"],
                "alice",
                False,
                before_commit=live,
            )
        )
        await review_due(self.library.note_playground, due, review_owned=review_execution)
        paused = await self.send("bob", "schedules", product="Note")
        self.assertEqual(paused["entries"][0]["state"], "paused")
        self.assertTrue(paused["entries"][0]["can_edit"])
        paused = await self.send(
            "bob",
            "schedule_reauthorize",
            product="Note",
            id=row,
            generation=paused["generation"],
            operation=str(uuid4()),
            confirmed=True,
        )
        self.assertEqual(paused["entries"][0]["state"], "paused")
        ownership = (await note._store.async_load())["schedules"][0]["ownership"]
        self.assertEqual((ownership["creator"], ownership["authorized_by"]), ("alice", "bob"))
        self.assertNotIn("controller_authorized", ownership)

        change = dict(
            op="delete",
            store_id=target,
            generation=paused["generation"],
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
        self.assertEqual(receipt["operation_id"], cancelled["operation_id"])
        self.assertEqual(receipt["committed_generation"], cancelled["committed_generation"])

    async def test_virtual_note_dispatch_keeps_a_linked_creators_exact_occurrence(self):
        note = self.install_virtual_note()
        target = VIRTUAL_NOTE_SCHEDULE_STORE_ID
        due = (datetime.now(UTC) + timedelta(days=1)).replace(second=0, microsecond=0)
        frame = frame_with("A").to_data()
        change = dict(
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
        await self.send(
            "alice", "schedule_change", product="Note", change=change, private=True, confirmed=False
        )
        captured = (await note._store.async_load())["schedules"][0]
        review = await self.send(
            "controller", "computer_review", kind="link", source="alice", target="bob"
        )
        await self.send(
            "controller", "computer_commit", operation=str(uuid4()), review=review, confirmed=True
        )
        self.assertIn(
            captured["ownership"]["group"], (await self.worker(self.roles.read))["aliases"]
        )
        execution = self.library.connected_library.schedule_requests.review_virtual_note_execution
        await review_due(note, due, review_owned=execution)
        published = await note.snapshot()
        self.assertEqual(published["frame"], frame)
        self.assertEqual((await note.schedules())["entries"], [])
        await review_due(note, due, review_owned=execution)
        self.assertEqual(await note.snapshot(), published)

    async def test_browser_virtual_note_schedule_uses_connected_policy_and_original(self):
        self.forbid_collection_policy()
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

        host = library.connected_schedules
        with (
            patch.object(carrier, "request", gateway),
            patch.object(host, "change", wraps=host.change) as mutate,
            patch.object(host, "_read_original", wraps=host._read_original) as recover,
        ):
            policy = await send({"op": "policy"})
            page = await send(
                {"op": "schedules", "product": "Note", "collection": policy["collection"]}
            )
            operation = str(uuid4())
            change = dict(
                op="create",
                store_id=target,
                generation=page["generation"],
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
            self.assertEqual(result["operation_id"], original["operation_id"])
            self.assertEqual(result["committed_generation"], original["committed_generation"])
            mutate.assert_awaited_once()
            recover.assert_awaited_once()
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

    async def create(self, actor="alice", *, private=False, confirmed=False, target=BOARD):
        state = await self.worker(self.store.snapshot)
        self.change = request(state, id=str(uuid4()), definition=definition(target=target))
        self.snapshot = await self.send(
            actor,
            "schedule_change",
            change=self.change,
            private=private,
            confirmed=confirmed,
        )
        return self.change["id"]

    async def add_second_target(self):
        other = str(uuid4())
        self.binding = BoardBindings(
            {BOARD: "synthetic", other: "second"}, frozenset({BOARD, other})
        )
        host = self.library.shared_settings.host
        before = await host.read(live)
        data = before.document()
        data["appearances"].append({"board": other, "appearance": "White"})
        data["appearances"].sort(key=lambda row: row["board"])
        await self.update_targets(before, data)
        return other

    async def test_native_flagship_review_uses_only_selected_descriptor(self):
        await self.assert_native_review("Flagship")

    async def test_native_note_review_uses_only_selected_descriptor(self):
        await self.assert_native_review("Note")

    async def assert_native_review(self, product):
        from custom_components.vestahome.domain.assistant_playground import (
            assistant_playground_identity,
        )
        from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget

        library = self.library
        publications = library.connected_library.publications
        publications.resolve = library.scheduler.resolve
        before = await library.shared_settings.host.read(live)
        sibling = assistant_playground_identity(before.context[0])
        library.assistant_playground = lambda: AssistantPlaygroundTarget(
            sibling, "sibling", "Heart"
        )
        library.target_presentation = lambda: {"synthetic": ("physical", "Desk")}

        def review():
            return publications.native_target(
                self.actors["controller"], live, before.context[2], "synthetic", self.target.product
            )

        self.target.product = product
        with self.assertRaisesRegex(LibraryError, "publication_target_unavailable"):
            await review()
        if product == "Note":
            await self.use_physical_note()
        else:
            await self.update_targets(before, profile_state(before).document())
        target, check = await review()
        check()
        self.assertIs(target.coordinator, self.target)
        self.assertEqual((target.identity, target.product), (BOARD, product))
        with patch.object(library.scheduler, "target_visible", return_value=False):
            with self.assertRaises(LibraryError):
                check()
            with self.assertRaises(LibraryError):
                await review()
        replacement = SimpleNamespace(closed=False, product=product)
        with patch.object(publications, "resolve", return_value=replacement):
            with self.assertRaises(LibraryError):
                check()
        other = "Note" if product == "Flagship" else "Flagship"
        with patch.object(self.target, "product", other):
            with self.assertRaises(LibraryError):
                await review()
        self.binding = BoardBindings({BOARD: "synthetic"}, frozenset({BOARD}))
        with self.assertRaises(LibraryError):
            check()
        self.assertFalse(publications.permits)
        self.assertEqual(self.sends, [])

    async def use_physical_note(self):
        before = await self.library.shared_settings.host.read(live)
        data = profile_state(before).document()
        data["boards"][0]["device_type"] = "Note"
        data["preferred"] = None
        await self.update_targets(before, data)
        self.target.product = "Note"

    async def update_targets(self, before, data):
        data["revision"] = str(before.revision + 1)
        await self.library.shared_settings.host.update(
            str(uuid4()),
            "admin-a",
            before,
            SharedSettings(json.dumps(data).encode()),
            self.binding.available,
            ZONES,
            CommitFence(live),
            live,
        )

    async def test_hidden_redacted_destination_cannot_receive_an_active_schedule(self):
        other = await self.add_second_target()
        scheduler = self.library.scheduler
        second = SimpleNamespace(closed=False)
        scheduler.resolve = {"synthetic": self.target, "second": second}.get
        scheduler.target_visible = lambda native: native != "second"
        identity = await self.create(private=True)
        page = await self.send("admin", "schedules", timing_edits=1)
        self.assertEqual([row["id"] for row in page["targets"]], [BOARD])
        self.assertTrue(page["entries"][0]["redacted"])
        policy = await self.send("admin", "policy")
        args = dict(
            id=identity,
            revision=str(page["entries"][0]["revision"]),
            store_id=page["store_id"],
            generation=page["generation"],
            operation=str(uuid4()),
            policy_revision=policy["policy_revision"],
            target_id=other,
            local="2026-11-07T10:00",
            repeat="weekly",
            confirmed=False,
        )
        before = await self.worker(self.store.snapshot)
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            await self.send("admin", "schedule_retime", **args)
        scheduler.target_visible = lambda _: True
        second.product = "Note"
        with self.assertRaisesRegex(LibraryError, "target_unavailable"):
            await self.send("admin", "schedule_retime", **args)
        second.product = "Flagship"
        await self.check_destination_retired("admin", "schedule_retime", **args)
        self.assertEqual(await self.worker(ScheduleStore(self.store.path).snapshot), before)
        # Commit a fresh review, lose its reply, then hide the destination.
        with (
            patch.object(self.store, "_after_commit", side_effect=OSError),
            self.assertRaisesRegex(LibraryError, "schedules_unavailable"),
        ):
            await self.send("admin", "schedule_retime", **args)
        scheduler.target_visible = lambda native: native != "second"
        reopened = self.library.service._schedules = ScheduleStore(self.store.path)
        with patch.object(reopened, "read_snapshot", wraps=reopened.read_snapshot) as read:
            receipt = await self.send(
                "admin", "schedule_original", store_id=args["store_id"], operation=args["operation"]
            )
        read.assert_called_once_with(original=args["operation"])
        self.assertEqual(receipt["outcome"], "committed")
        settled = await self.worker(reopened.snapshot)
        self.assertEqual(settled["generation"], before["generation"] + 1)
        self.assertEqual(settled["entries"][0]["target_id"], other)
        for key in ("message", "ownership", "options"):
            self.assertEqual(before["entries"][0][key], settled["entries"][0][key])
        self.assertTrue((await self.send("admin", "schedules"))["entries"][0]["redacted"])
        await self.send(
            "alice",
            "schedule_change",
            change=request(settled, "delete", id=identity, confirm=True),
            private=False,
            confirmed=True,
        )
        self.assertFalse((await self.worker(reopened.snapshot))["entries"])
        self.assertEqual(self.sends, [])

    async def check_destination_retired(self, actor, command, **args):
        epoch = 0
        before = await self.worker(self.store.snapshot)
        recheck = CommitFence._check_on_loop

        def stamp(_):
            asyncio.get_running_loop()
            return epoch

        def hide_show(fence):
            nonlocal epoch
            epoch += 1
            recheck(fence)

        with (
            patch.object(self.library.scheduler, "target_visibility_stamp", stamp),
            patch.object(CommitFence, "_check_on_loop", hide_show),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await self.send(actor, command, **args)
        self.assertEqual(epoch, 1)
        self.assertEqual(await self.worker(ScheduleStore(self.store.path).snapshot), before)
        self.assertEqual(self.sends, [])

    async def test_schedule_picker_write_and_execution_reject_wrong_product_or_delivery(self):
        from custom_components.vestahome.domain.publication_content import encode

        await self.use_physical_note()
        before = await self.worker(self.store.snapshot)
        self.target.product = "Flagship"
        with self.subTest(phase="picker"):
            self.assertEqual((await self.send("alice", "schedules"))["targets"], [])
        with self.subTest(phase="save"):
            with self.assertRaisesRegex((ScheduleError, LibraryError), "target_unavailable"):
                await self.create()
            self.assertEqual(await self.worker(ScheduleStore(self.store.path).snapshot), before)
        self.target.product = "Note"
        change = request(
            before,
            id=str(uuid4()),
            definition=definition(target=BOARD) | {"message": encode(frame_with("A"))},
        )
        await self.send("alice", "schedule_change", change=change, private=True, confirmed=False)
        saved = await self.worker(self.store.snapshot)
        execution = self.library.connected_schedules.execution
        reviewed = await execution(saved["entries"][0])
        self.target.virtual = True
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            reviewed.check_target()
        self.assertIsNone(await execution(saved["entries"][0]))
        self.assertEqual((await self.send("alice", "schedules"))["targets"], [])
        self.assertEqual(await self.worker(ScheduleStore(self.store.path).snapshot), saved)
        self.assertEqual(self.sends, [])

    async def test_hide_can_pause_private_work_while_delivery_is_already_blocked(self):
        identity = await self.create(private=True)
        scheduler = self.library.scheduler
        scheduler.target_visible = lambda _: False
        active = await self.worker(self.store.snapshot)
        entry = active["entries"][0]
        self.assertIsNone(await self.library.connected_schedules.execution(entry))
        self.target.virtual = True
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            await scheduler.pause_for_visibility({"synthetic"})
        self.assertEqual(await self.worker(self.store.snapshot), active)
        self.target.virtual = False
        await scheduler.pause_for_visibility({"synthetic"})
        paused = await self.worker(self.store.snapshot)
        row = paused["entries"][0]
        self.assertEqual((row["id"], row["state"]), (identity, "paused"))
        self.assertEqual(row["ownership"], entry["ownership"])
        self.assertEqual(self.sends, [])

    async def test_physical_note_admits_create_edit_and_resume_only_for_reviewed_destination(self):
        from custom_components.vestahome.domain.publication_content import encode

        await self.use_physical_note()
        scheduler = self.library.scheduler

        def visible(_):
            asyncio.get_running_loop()
            return True

        scheduler.target_visible = visible
        identity = str(uuid4())
        fields = definition(target=BOARD, repeat="daily") | {"message": encode(frame_with("A"))}
        create = request(self.snapshot, id=identity, definition=fields)
        await self.check_destination_retired(
            "alice", "schedule_change", change=create, private=True, confirmed=False
        )
        page = await self.send(
            "alice", "schedule_change", change=create, private=True, confirmed=False
        )
        fields = fields | {"local": "2026-11-07T10:00"}
        edit = request(page, "edit", id=identity, definition=fields)
        await self.check_destination_retired(
            "alice", "schedule_change", change=edit, private=True, confirmed=False
        )
        scheduler.target_visible = lambda _: False
        await scheduler.pause_for_visibility({"synthetic"})
        scheduler.target_visible = visible
        state = await self.worker(self.store.snapshot)
        self.assertEqual(state["entries"][0]["state"], "paused")
        resume = request(state, "resume", id=identity, revision=state["entries"][0]["revision"])
        await self.check_destination_retired(
            "alice", "schedule_change", change=resume, private=False, confirmed=False
        )
        with patch.object(self.store, "read_snapshot", wraps=self.store.read_snapshot) as read:
            result = await self.send(
                "alice", "schedule_change", change=resume, private=False, confirmed=False
            )
        read.assert_called_once_with(entry=identity)
        self.assertEqual(result["entries"][0]["state"], "active")
        self.assertTrue(result["entries"][0]["private"])
        self.assertFalse(self.sends)

    async def test_schedule_hold_follows_publication_target_only(self):
        self.forbid_collection_policy()
        other = await self.add_second_target()
        self.library.scheduler.resolve = {
            "synthetic": self.target,
            "second": SimpleNamespace(closed=False),
        }.get
        self.target.publish_status = "sending"
        with self.assertRaisesRegex(LibraryError, "target_unavailable"):
            await self.create()
        identity = await self.create(target=other)
        self.assertEqual([row["id"] for row in self.snapshot["entries"]], [identity])
        self.assertEqual(self.sends, [])

    async def test_schedule_commit_rechecks_physical_publication_for_each_content_kind(self):
        from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
        from custom_components.vestahome.domain.publication_content import encode

        recheck = CommitFence._check_on_loop

        def pending(fence):
            self.target.readback_status = "pending"
            recheck(fence)

        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            if product == "Note":
                await self.use_physical_note()
            for rotation in (False, True):
                with self.subTest(product=product, rotation=rotation):
                    state = await self.worker(self.store.snapshot)
                    fields = definition(target=BOARD)
                    fields["message"] = (
                        self.scheduled_rotation(frame) if rotation else encode(frame)
                    )
                    op = "schedule_rotation_change" if rotation else "schedule_change"
                    change = request(state, id=str(uuid4()), definition=fields)
                    self.target.readback_status = "idle"
                    with (
                        patch.object(CommitFence, "_check_on_loop", pending),
                        self.assertRaisesRegex(LibraryError, "target_unavailable"),
                    ):
                        await self.send("alice", op, change=change, private=True, confirmed=False)
                    self.assertEqual(self.target.readback_status, "pending")
                    self.assertEqual(
                        await self.worker(ScheduleStore(self.store.path).snapshot), state
                    )
                    self.assertEqual(self.sends, [])

    async def test_publication_after_schedule_claim_does_not_retire_its_receipt(self):
        claim = CommitFence.claim

        def after_claim(fence):
            claim(fence)
            self.target.publish_status = "sending"

        with patch.object(CommitFence, "claim", after_claim):
            identity = await self.create()
        reopened = await self.worker(ScheduleStore(self.store.path).snapshot)
        self.assertEqual([entry["id"] for entry in reopened["entries"]], [identity])
        self.assertEqual(self.snapshot["entries"][0]["id"], identity)
        self.assertEqual(self.sends, [])

    async def test_two_due_targets_share_one_quiet_hours_read_and_settle_on_one_tick(self):
        other = await self.add_second_target()
        host = self.library.shared_settings.host
        second_sends = []

        async def publish_second(message, *, admission, **_options):
            admission()
            second_sends.append(message)

        scheduler = self.library.scheduler
        scheduler.resolve = {
            "synthetic": self.target,
            "second": SimpleNamespace(closed=False, async_publish=publish_second),
        }.get
        await self.create()
        await self.create(target=other)
        await scheduler.tick()
        self.now += timedelta(minutes=1)

        # Bring both independent workers to the policy boundary together.
        # Keep the real host, store, authority checks, claims and settlement.
        read = host.read
        together = asyncio.Event()
        arrivals = 0

        async def overlap(admission):
            nonlocal arrivals
            arrivals += 1
            if arrivals == 2:
                together.set()
            await together.wait()
            return await read(admission)

        with (
            patch.object(host, "read", overlap),
            patch.object(host.store, "read", wraps=host.store.read) as read_settings,
        ):
            async with asyncio.timeout(5):
                await scheduler.tick()
        self.assertEqual(arrivals, 2)
        self.assertEqual(read_settings.call_count, 1)
        self.assertEqual((len(self.sends), len(second_sends)), (1, 1))
        reopened = await self.worker(ScheduleStore(self.store.path).snapshot)
        self.assertEqual(reopened["entries"], [])
        await scheduler.tick()
        self.assertEqual((len(self.sends), len(second_sends)), (1, 1))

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
        controller_tagged = await self.send(
            "controller", "schedules", timing_edits=1, snapshot_tag=None
        )
        controller_tag = controller_tagged.pop("snapshot_tag")
        self.assertEqual(controller_tagged, page)
        self.assertEqual(
            await self.send("controller", "schedules", timing_edits=1, snapshot_tag=controller_tag),
            dict(collection=page["collection"], snapshot_tag=controller_tag, unchanged=True),
        )
        admin = await self.send("admin", "schedules", timing_edits=1)
        self.assertNotIn("can_retime", admin["entries"][0])
        admin_tagged = await self.send(
            "admin", "schedules", timing_edits=1, snapshot_tag=controller_tag
        )
        self.assertNotEqual(admin_tagged.pop("snapshot_tag"), controller_tag)
        self.assertEqual(admin_tagged, admin)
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
                await self.worker(
                    partial(
                        self.store.mutate,
                        request(state, "delete", id=identity, confirm=True),
                        self.now,
                        "UTC",
                    )
                )
                # Compare all durable originals before and after refused handoff.
                # The edit response carries only its own original until FIFO eviction.
                state = await self.worker(self.store.snapshot)
                self.assertEqual(len(state["receipts"]), 2)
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

    async def test_cancelled_fresh_commit_leaves_shared_history_without_schedule_state(self):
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
        page = await self.send("controller", "schedules")
        self.assertEqual(page["state"], "uninitialized")
        self.assertIsNone(page["store_id"])
        with self.assertRaisesRegex((ScheduleError, LibraryError), "connected_unauthorized"):
            await self.send(
                "alice", "schedule_initialize", confirmed=True, store_id=None, generation=None
            )
        self.assertEqual(await self.worker(self.store.path.read_bytes), retained)
        page = await self.send(
            "controller", "schedule_initialize", confirmed=True, store_id=None, generation=None
        )
        self.assertEqual(page["entries"], [])
        self.assertIsNotNone(page["store_id"])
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

        host = self.library.connected_schedules
        with (
            patch.object(participant, "read", read_then_retire),
            patch.object(host, "request", wraps=host.request) as routed,
        ):
            for product in ("Flagship", "Note"):
                fields = {"product": "Note"} if product == "Note" else {}
                with (
                    self.subTest(product=product),
                    self.assertRaisesRegex(
                        (ScheduleError, LibraryError), "connected_policy_changed"
                    ),
                ):
                    await self.send("alice", "schedules", **fields)
        self.assertEqual(routed.await_count, 2)
        for call in routed.await_args_list:
            self.assertNotIn("product", call.args[1])
        self.assertEqual(self.sends, [])

    async def test_virtual_note_schedule_preview_reports_policy_loss_at_reply(self):
        note = self.install_virtual_note()
        participant = self.library.shared_settings.host

        async def preview_then_retire(*_, snapshot):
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

    async def test_schedule_projection_checks_revoke_after_redacting_private_entries(self):
        from custom_components.vestahome import connected_schedule_host

        await self.create(private=True)
        project = connected_schedule_host.project
        projected = []

        def revoke(*args, **kwargs):
            row = project(*args, **kwargs)
            projected.append(row)
            self.roles.change(
                self.roles.read()["revision"],
                lambda document: document["computers"]["bob"].update(approved=False),
                live,
            )
            return row

        with (
            patch.object(connected_schedule_host, "project", revoke),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await self.send("bob", "schedules")
        self.assertTrue(projected[0]["redacted"])
        self.assertIsNone(projected[0]["author"])
        self.assertNotIn("message", projected[0])
        self.assertFalse(self.sends)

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

    async def test_reopened_schedule_original_refuses_revocation_during_exact_read(self):
        await self.create(private=True)
        before = await self.worker(self.store.snapshot)
        reopened = self.library.service._schedules = ScheduleStore(self.store.path)
        arguments = dict(store_id=self.change["store_id"], operation=self.change["request_id"])
        read = reopened.read_snapshot

        def revoke_after_read(*, original):
            self.assertEqual(original, arguments["operation"])
            state = read(original=original)
            role_fixture.set_approval(
                self.roles, self.roles.read()["revision"], "alice", False, before_commit=live
            )
            return state

        with (
            patch.object(reopened, "read_snapshot", revoke_after_read),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            await self.send("alice", "schedule_original", **arguments)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            await self.send("admin", "schedule_original", **arguments)
        roles = await self.worker(self.roles.read)
        await self.worker(
            partial(
                role_fixture.set_approval,
                self.roles,
                roles["revision"],
                "alice",
                True,
                before_commit=live,
            )
        )
        with patch.object(reopened, "read_snapshot", wraps=read) as snapshots:
            receipt = await self.send("alice", "schedule_original", **arguments)
        snapshots.assert_called_once_with(original=arguments["operation"])
        self.assertEqual(receipt["operation_id"], arguments["operation"])
        self.assertEqual(receipt["outcome"], "committed")
        self.assertEqual(await self.worker(reopened.snapshot), before)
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
        with patch(
            "custom_components.vestahome.schedule_rows._decode_row",
            side_effect=AssertionError("connected list loaded publication content"),
        ):
            listed = await self.send("admin", "schedules")
        self.assertEqual(listed["entries"], self.snapshot["entries"])
        exact = await self.send(
            "admin", "schedule_get", id=row["id"], generation=listed["generation"]
        )
        self.assertTrue(exact["entry"]["quiet_approved"])
        self.assertIn("message", exact["entry"])
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        await self.library.scheduler.tick()
        await self.library.scheduler.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_ordinary_schedule_reauthorizes_only_the_reviewed_occurrence(self):
        await self.check_blind_reauthorization(note=False)

    async def test_claimed_schedule_rejects_even_confirmed_controller_approval(self):
        identity = await self.create(private=True)
        await self.worker(partial(self.store.claim, identity, 1, authorize=lambda *_: None))
        state = await self.worker(self.store.snapshot)
        self.assertEqual(state["entries"][0]["state"], "claimed")
        with self.assertRaisesRegex((LibraryError, ScheduleError), "schedule_running"):
            await self.send(
                "controller",
                "schedule_reauthorize",
                id=identity,
                generation=str(state["generation"]),
                operation=str(uuid4()),
                confirmed=True,
            )
        self.assertEqual(await self.worker(ScheduleStore(self.store.path).snapshot), state)
        self.assertEqual(self.sends, [])

    async def test_virtual_note_reauthorizes_only_the_reviewed_occurrence(self):
        await self.check_blind_reauthorization(note=True)

    async def private_occurrences(self, note):
        if not note:
            first = await self.create(private=True)
            self.library.scheduler.resolve = {
                "synthetic": self.target,
                "second": SimpleNamespace(closed=False),
            }.get
            second = await self.create(private=True, target=await self.add_second_target())
            await self.library.scheduler.pause_for_visibility({"synthetic"})
            return first, second
        history = await self.worker(lambda: self.store.history.repository)
        adapter = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(adapter.initialize_note_target)
        self.library.note_playground = NotePlayground(adapter)
        ids = (str(uuid4()), str(uuid4()))
        for index, identity in enumerate(ids):
            due = (datetime.now(UTC) + timedelta(days=index + 1)).replace(hour=12, minute=0)
            await self.send(
                "alice",
                "schedule_change",
                product="Note",
                change=dict(
                    op="create",
                    store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID,
                    generation=str(index),
                    request_id=str(uuid4()),
                    id=identity,
                    definition=dict(
                        target_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID,
                        local=due.strftime("%Y-%m-%dT%H:%M"),
                        repeat="once",
                        message=frame_with("A").to_data(),
                        options={},
                    ),
                ),
                private=True,
                confirmed=False,
            )
        return ids

    async def check_blind_reauthorization(self, *, note):
        from custom_components.vestahome import schedule_rows
        from custom_components.vestahome.gateway_approvals import ApprovalError

        scope = {"product": "Note"} if note else {}
        first, second = await self.private_occurrences(note)
        page = await self.send("controller", "schedules", **scope)
        before = await self.worker(self.store.snapshot)
        rows = "note_entries" if note else "entries"
        previous = {r["id"]: r for r in before[rows]}
        if not note:
            self.assertEqual(previous[first]["state"], "paused")
        args = dict(
            **scope,
            id=first,
            generation=page["generation"],
            operation=str(uuid4()),
            confirmed=True,
        )

        async def approve(actor="controller", **changes):
            return await self.send(actor, "schedule_reauthorize", **(args | changes))

        for actor in ("bob", "admin"):
            with self.assertRaisesRegex((LibraryError, ScheduleError), "connected_unauthorized"):
                await approve(actor)
        with self.assertRaisesRegex((LibraryError, ScheduleError), "confirmation_required"):
            await approve(confirmed=False)
        with self.assertRaisesRegex((LibraryError, ScheduleError), "stale_schedules"):
            await approve(generation="1")
        with (
            patch.object(CommitFence, "claim", side_effect=ApprovalError()),
            self.assertRaises((LibraryError, ScheduleError)),
        ):
            await approve()
        self.assertEqual(await self.worker(ScheduleStore(self.store.path).snapshot), before)
        with (
            patch.object(schedule_rows, "write_rows", side_effect=AssertionError),
            patch.object(schedule_rows, "_serialize", wraps=schedule_rows._serialize) as writes,
        ):
            response = await approve()
        self.assertTrue(
            all(row["redacted"] and "message" not in row for row in response["entries"])
        )
        self.assertEqual(
            [call.args[1]["id"] for call in writes.call_args_list if call.args[0] == rows], [first]
        )
        committed = await self.worker(ScheduleStore(self.store.path).snapshot)
        actual = {r["id"]: r for r in committed[rows]}
        self.assertEqual(actual[second], previous[second])
        expected = previous[first] | {
            "ownership": previous[first]["ownership"]
            | {"controller_authorized": True, "authorized_by": None}
        }
        if not note:
            expected["revision"] += 1
        self.assertEqual(actual[first], expected)
        await self.check_authorizer_capture(actual[first], second)
        self.assertEqual((await approve())["generation"], response["generation"])
        with self.assertRaisesRegex((LibraryError, ScheduleError), "schedule_operation_reused"):
            await approve(id=second)
        self.assertEqual(await self.worker(ScheduleStore(self.store.path).snapshot), committed)
        await self.check_reopened_approval(note, args, page["store_id"])
        self.assertEqual(self.sends, [])

    async def check_authorizer_capture(self, entry, second):
        from custom_components.vestahome.connected_schedule_requests import capture_scheduled_actor

        unapproved = entry | {"id": second, "ownership": entry["ownership"].copy()}
        del unapproved["ownership"]["controller_authorized"]
        authority = self.library.connected_library.authority
        roles = await self.worker(self.roles.read)
        self.assertTrue(
            (
                await self.worker(partial(capture_scheduled_actor, authority, roles, entry))
            ).actor.controller
        )
        with self.assertRaisesRegex(ScheduleError, "connected_unauthorized"):
            await self.worker(partial(capture_scheduled_actor, authority, roles, unapproved))
        if entry["target_id"] == VIRTUAL_NOTE_SCHEDULE_STORE_ID:
            review = self.library.connected_library.schedule_requests.review_virtual_note_execution
            groups, check, _ = await review([entry, unapproved])
            check()
            self.assertEqual(groups, {entry["id"]: entry["ownership"]["group"]})

    async def check_reopened_approval(self, note, args, store_id, *, actor="controller"):
        reopened = ScheduleStore(self.store.path)
        if note:
            await self.worker(reopened.snapshot)
            history = await self.worker(lambda: reopened.history.repository)
            host = self.library.note_playground = NotePlayground(
                NoteHistoryStore(history, reopened, execute=self.worker)
            )
            method = "schedule_original"
        else:
            host = self.library.service._schedules = reopened
            method = "read_snapshot"
        scope = {"product": "Note"} if note else {}
        with patch.object(host, method, wraps=getattr(host, method)) as lookup:
            receipt = await self.send(
                actor,
                "schedule_original",
                operation=args["operation"],
                store_id=store_id,
                **scope,
            )
        lookup.assert_called_once()
        self.assertEqual(receipt["operation_id"], args["operation"])
        self.assertEqual(receipt["outcome"], "committed")

    async def test_revoked_creator_stays_paused_after_blind_controller_reauthorization(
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
        self.assertEqual(state["entries"][0]["state"], "paused")
        await self.send(
            "controller",
            "schedule_reauthorize",
            id=identity,
            generation=str(state["generation"]),
            operation=str(uuid4()),
            confirmed=True,
        )
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])
        row = (await self.worker(ScheduleStore(self.store.path).snapshot))["entries"][0]
        self.assertEqual(row["state"], "paused")
        self.assertTrue(row["ownership"]["controller_authorized"])

    async def test_reapproval_requires_resume_for_physical_flagship_board(self):
        await self.check_rapid_reapproval("Flagship", virtual=False)

    async def test_reapproval_requires_resume_for_physical_note_board(self):
        await self.check_rapid_reapproval("Note", virtual=False)

    async def test_reapproval_requires_resume_for_virtual_flagship_board(self):
        await self.check_rapid_reapproval("Flagship", virtual=True)

    async def test_reapproval_requires_resume_for_virtual_note_board(self):
        await self.check_rapid_reapproval("Note", virtual=True)

    async def test_reapproval_requires_resume_for_physical_flagship_rotation(self):
        await self.check_rapid_reapproval("Flagship", virtual=False, rotation=True)

    async def test_reapproval_requires_resume_for_physical_note_rotation(self):
        await self.check_rapid_reapproval("Note", virtual=False, rotation=True)

    async def test_reapproval_requires_resume_for_virtual_flagship_rotation(self):
        await self.check_rapid_reapproval("Flagship", virtual=True, rotation=True)

    async def test_reapproval_requires_resume_for_virtual_note_rotation(self):
        await self.check_rapid_reapproval("Note", virtual=True, rotation=True)

    async def check_rapid_reapproval(self, product, *, virtual, rotation=False):
        from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
        from custom_components.vestahome.domain.publication_content import encode

        note_board_scope = virtual and product == "Note" and not rotation
        scope = {"product": "Note"} if note_board_scope else {}
        partition = "note_entries" if note_board_scope else "entries"
        fields = definition(repeat="daily", target=BOARD)
        if product == "Note" and virtual:
            history = await self.worker(lambda: self.store.history.repository)
            adapter = NoteHistoryStore(history, self.store, execute=self.worker)
            await self.worker(adapter.initialize_note_target)
            self.library.note_playground = NotePlayground(adapter)
            fields.update(
                target_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID, message=frame_with("A").to_data()
            )
        elif virtual:
            fields["target_id"] = await self.use_virtual_flagship()
        elif product == "Note":
            await self.use_physical_note()
            fields["message"] = encode(frame_with("A"))
        if rotation:
            frame = NoteMessage.blank() if product == "Note" else LogicalMessage.blank()
            fields["message"] = self.scheduled_rotation(frame)
        identity = str(uuid4())
        page = await self.send("alice", "schedules", **scope)
        page = await self.send(
            "alice",
            "schedule_rotation_change" if rotation else "schedule_change",
            change=request(page, id=identity, definition=fields),
            private=True,
            confirmed=False,
            **scope,
        )

        def cycle_approval():
            def same_group(value):
                value["computers"]["admin"]["group"] = value["computers"]["alice"]["group"]

            self.roles.change(self.roles.read()["revision"], same_group, live)
            revision = self.roles.read()["revision"]
            role_fixture.set_approval(self.roles, revision, "alice", False, before_commit=live)
            role_fixture.set_approval(self.roles, revision + 1, "alice", True, before_commit=live)
            return type(self.roles)(self.roles.path).read()["schedule_revocations"]["alice"]

        stamp = await self.worker(cycle_approval)
        self.now += timedelta(days=1, minutes=2)
        paused = await self.send("alice", "schedules", **scope)
        self.assertEqual(paused["entries"][0]["state"], "paused")
        self.assertNotEqual(page["generation"], paused["generation"])
        peer = await self.send("bob", "schedules", **scope)
        self.assertTrue(peer["entries"][0]["redacted"])
        self.assertNotIn("message", peer["entries"][0])
        self.assertNotIn("authorized_after", json.dumps(paused))
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])
        change = request(paused, "resume", id=identity, revision=paused["entries"][0]["revision"])
        before = await self.worker(ScheduleStore(self.store.path).snapshot)
        for flag in ("private", "confirmed"):
            with self.subTest(flag=flag):
                with self.assertRaisesRegex(LibraryError, "invalid_schedule_request"):
                    await self.send(
                        "alice",
                        "schedule_change",
                        change=change,
                        private=flag == "private",
                        confirmed=flag == "confirmed",
                        **scope,
                    )
                # Reopen to catch a committed occurrence or retained receipt behind an error.
                self.assertEqual(await self.worker(ScheduleStore(self.store.path).snapshot), before)
                self.assertEqual(self.sends, [])
        # Two computers from the owning group reviewed the same paused occurrence.
        # Whichever wins, the losing request must leave no receipt or second mutation.
        requests = {"alice": change, "admin": change | {"request_id": str(uuid4())}}
        results = await asyncio.gather(
            *(
                self.send(
                    actor, "schedule_change", change=item, private=False, confirmed=False, **scope
                )
                for actor, item in requests.items()
            ),
            return_exceptions=True,
        )
        outcomes = dict(zip(requests, results, strict=True))
        winners = [actor for actor, result in outcomes.items() if isinstance(result, dict)]
        self.assertEqual(len(winners), 1, results)
        winner = winners[0]
        loser = next(actor for actor in requests if actor != winner)
        rejection = outcomes[loser]
        self.assertIsInstance(rejection, LibraryError)
        self.assertEqual(rejection.code, "stale_schedules")
        # Discard both responses. On restart only the winner has an exact original.
        await self.check_reopened_approval(
            note_board_scope,
            {"operation": requests[winner]["request_id"]},
            page["store_id"],
            actor=winner,
        )
        self.assertIsNone(
            await self.send(
                loser,
                "schedule_original",
                operation=requests[loser]["request_id"],
                store_id=page["store_id"],
                **scope,
            )
        )
        rows = (await self.worker(ScheduleStore(self.store.path).snapshot))[partition]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["local"], "2026-10-21T12:01")
        self.assertEqual(rows[0]["target_id"], fields["target_id"])
        self.assertEqual(
            rows[0]["ownership"], before[partition][0]["ownership"] | {"authorized_after": stamp}
        )
        self.assertTrue(rows[0]["ownership"]["private"])
        after = await self.send("alice", "schedules", **scope)
        self.assertEqual(int(after["generation"]), int(paused["generation"]) + 1)
        self.assertEqual(after["entries"][0]["state"], "active")
        self.assertEqual(self.sends, [])

    async def test_revoke_and_reapprove_between_capture_and_claim_retires_worker_result(self):
        await self.create()
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        connected = self.library.connected_library
        call = connected._call
        intercepted = False

        async def intercept(method, **kwargs):
            nonlocal intercepted
            result = await call(method, **kwargs)
            if getattr(method, "__name__", "") == "capture" and not intercepted:
                intercepted = True
                for approved in (False, True):
                    await self.worker(
                        partial(
                            role_fixture.set_approval,
                            self.roles,
                            self.roles.snapshot["revision"],
                            "alice",
                            approved,
                            before_commit=live,
                        )
                    )
            return result

        with patch.object(connected, "_call", intercept):
            await self.library.scheduler.tick()
        self.assertTrue(intercepted)
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])
        self.assertEqual((await self.worker(self.store.snapshot))["entries"][0]["state"], "paused")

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

    async def test_replaced_native_coordinator_after_claim_never_inherits_delivery(self):
        await self.create()
        scheduler = self.library.scheduler
        await scheduler.tick()
        self.now += timedelta(minutes=1)
        call = scheduler.call
        previous = self.target

        async def replace_after_claim(method, *args, **kwargs):
            result = await call(method, *args, **kwargs)
            if method == self.store.claim and result[0] is not None:
                self.target = SimpleNamespace(closed=False, async_publish=previous.async_publish)
            return result

        scheduler.call = replace_after_claim
        await scheduler.tick()
        await scheduler.tick()
        self.assertIsNot(self.target, previous)
        self.assertEqual(self.sends, [])
        state = await self.worker(self.store.snapshot)
        self.assertNotEqual(state["entries"][0]["state"], "active")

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

    async def test_detached_executor_never_fails_over(self):
        await self.create()
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=1)
        self.library.service.connected_schedules = None
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])

    async def test_flagship_resume_cannot_reauthorize_a_replacement(self):
        await self.check_replacement(definition(target=BOARD))

    async def test_physical_note_resume_cannot_reauthorize_a_replacement(self):
        from custom_components.vestahome.domain.publication_content import encode

        await self.use_physical_note()
        await self.check_replacement(
            definition(target=BOARD) | {"message": encode(frame_with("A"))}
        )

    async def test_virtual_note_resume_cannot_reauthorize_a_replacement(self):
        history = await self.worker(lambda: self.store.history.repository)
        adapter = NoteHistoryStore(history, self.store, execute=self.worker)
        await self.worker(adapter.initialize_note_target)
        self.library.note_playground = NotePlayground(adapter)
        await self.check_replacement(
            definition(target=VIRTUAL_NOTE_SCHEDULE_STORE_ID)
            | {"message": frame_with("A").to_data()},
            virtual=True,
        )

    async def test_flagship_rotation_resume_cannot_reauthorize_a_replacement(self):
        from custom_components.vestahome.domain.message import LogicalMessage

        await self.check_rotation_replacement(LogicalMessage.blank())

    async def test_note_rotation_resume_cannot_reauthorize_a_replacement(self):
        from custom_components.vestahome.domain.message import NoteMessage

        await self.use_physical_note()
        await self.check_rotation_replacement(NoteMessage.blank())

    def scheduled_rotation(self, message):
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
        from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry

        self.library.connected_rotations.clock = lambda: self.now
        content = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, message) for _ in range(2))
        )
        return encode(content)

    async def check_rotation_replacement(self, message):
        fields = definition(target=BOARD) | {"message": self.scheduled_rotation(message)}
        await self.check_replacement(fields, rotation=True)

    async def check_replacement(self, fields, *, virtual=False, rotation=False):
        scope = {"product": "Note"} if virtual else {}
        partition = "note_entries" if virtual else "entries"
        identity = str(uuid4())
        page = await self.send("alice", "schedules", **scope)

        async def change(actor, action, **kwargs):
            return await self.send(
                actor,
                "schedule_rotation_change"
                if rotation and action != "resume"
                else "schedule_change",
                change=request(page, action, id=identity, **kwargs),
                private=action != "resume",
                confirmed=False,
                **scope,
            )

        async def reopened_row():
            return (await self.worker(ScheduleStore(self.store.path).snapshot))[partition][0]

        page = await change("alice", "create", definition=fields)
        before = (await reopened_row())["ownership"]
        if virtual:
            note = self.library.note_playground
            await note.set_preferences((await note.snapshot())["revision"], visible=False)
            await note.set_preferences((await note.snapshot())["revision"], visible=True)
        else:
            await self.library.scheduler.pause_for_visibility({"synthetic"})
        page = await self.send("alice", "schedules", **scope)
        self.assertEqual(page["entries"][0]["state"], "paused")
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
                "bob",
                "schedule_rotation_get" if rotation else "schedule_get",
                id=identity,
                generation=page["generation"],
                **scope,
            )
            self.assertFalse(own["entry"]["redacted"])
        with self.assertRaisesRegex((LibraryError, ScheduleError), "connected_unauthorized"):
            await change("bob", "resume", revision=page["entries"][0]["revision"])
        page = await change("bob", "edit", definition=fields | {"local": "2026-10-19T12:02"})
        edited = await reopened_row()
        self.assertEqual(edited["ownership"], before)
        self.assertEqual(edited["state"], "paused")
        self.assertEqual(edited["local"], "2026-10-19T12:02")
        if virtual:
            review = self.library.connected_library.schedule_requests.review_virtual_note_execution
            groups, check, _ = await review([edited])
            check()
            self.assertEqual(groups, {})
        await self.library.scheduler.tick()
        self.now += timedelta(minutes=2)
        if not virtual:
            await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])
        approval = dict(
            id=identity,
            generation=page["generation"],
            operation=str(uuid4()),
            confirmed=True,
            **scope,
        )
        page = await self.send("bob", "schedule_reauthorize", **approval)
        await self.check_reopened_approval(virtual, approval, page["store_id"], actor="bob")
        self.assertEqual((await reopened_row())["ownership"], before | {"authorized_by": "bob"})
        self.assertEqual((await reopened_row())["state"], "paused")
        await self.library.scheduler.tick()
        self.assertEqual(self.sends, [])
        page = await change(
            "bob", "resume", revision=page["entries"][0]["revision"], local="2026-10-19T12:03"
        )
        self.assertEqual((await reopened_row())["state"], "active")
        self.now += timedelta(minutes=1)
        if virtual:
            note = self.library.note_playground
            await review_due(note, self.now, review_owned=review)
            snapshot = await note.snapshot()
            self.assertEqual(snapshot["frame"], fields["message"])
            await review_due(note, self.now, review_owned=review)
            self.assertEqual(await note.snapshot(), snapshot)
        else:
            await self.library.scheduler.tick()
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
