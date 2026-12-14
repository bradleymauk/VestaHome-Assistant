"""Prove isolated publication, persistence and write admission for Playground Assistant Note."""

import asyncio
import copy
import hashlib
import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from custom_components.vestahome.connected_library_wire import parse
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_SCHEDULE_STORE_ID
from custom_components.vestahome.domain.history import HistoryError, identity
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import (
    LogicalMessage,
    NoteMessage,
    NoteMessageFormatError,
)
from custom_components.vestahome.domain.scheduling import ScheduleError, definition
from custom_components.vestahome.native_publication import (
    capture_native_publication_context,
    native_virtual_note_publication,
)
from custom_components.vestahome.note_playground import TARGET_ID, NotePlayground
from custom_components.vestahome.note_schedule_request import execute_note_schedule
from tests.test_animation_player import SocketFreeTestLoop
from tests.test_schedule_authority import production_body

ACTOR = "a" * 64
OTHER_ACTOR = "b" * 64


class MemoryStore:
    def __init__(self):
        self.data = None
        self.reject_save = False

    async def async_load(self):
        return copy.deepcopy(self.data)

    async def async_save(self, data):
        await asyncio.sleep(0)
        if self.reject_save:
            raise OSError("simulated write failure")
        self.data = copy.deepcopy(data)


class FileStore:
    def __init__(self, path):
        self.path = path

    async def async_load(self):
        return json.loads(self.path.read_text()) if self.path.exists() else None

    async def async_save(self, data):
        self.path.write_text(json.dumps(data))


def frame_with(value):
    frame = NoteMessage.blank().to_data()
    frame["bits"][2][14] = value
    return NoteMessage.from_data(frame)


async def publish_frame(owner, revision, frame):
    async def check():
        pass

    result = await owner.publication(
        {
            "op": "publish_execute",
            "collection": str(uuid4()),
            "operation": str(uuid4()),
            "revision": revision,
            "frame": frame,
        },
        ACTOR,
        check,
    )
    return (
        NoteMessage.from_data(result["frame"]),
        result["revision"],
        result["receipt"]["committed"],
    )


class NoteScheduleBoundaryTests(unittest.TestCase):
    def test_existing_scheduler_rejects_note_payload_even_with_a_flagship_target(self):
        schedule = {
            "target_id": "flagship",
            "local": "2026-12-01T14:00",
            "repeat": "once",
            "message": LogicalMessage.blank().to_data(),
            "options": {},
        }
        self.assertEqual(definition(schedule), schedule)
        with self.assertRaises(ScheduleError):
            definition({**schedule, "message": NoteMessage.blank().to_data()})


class NotePlaygroundTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_native_observation_time_comes_from_confirmed_content_and_survives_reopen(self):
        store = MemoryStore()
        owner = NotePlayground(store)
        await owner.native_schedule_visibility()
        self.assertIsNone(owner.last_observed_at)
        await publish_frame(owner, 0, frame_with("A"))
        observed = owner.last_observed_at
        self.assertIsNotNone(observed)
        restarted = NotePlayground(store)
        for _ in range(2):
            await restarted.native_schedule_visibility()
            self.assertEqual(restarted.last_observed_at, observed)
        await publish_frame(restarted, 0, frame_with("B"))
        self.assertEqual(restarted.last_observed_at, observed)

    async def test_committed_slot_keeps_its_current_hint_after_cancellation_until_next_revision(
        self,
    ):
        entered, release = asyncio.Event(), asyncio.Event()

        class HeldStore(MemoryStore):
            async def async_save(self, data):
                entered.set()
                await release.wait()
                await super().async_save(data)

        async def check():
            pass

        store = HeldStore()
        note = NotePlayground(store)
        options = {"strategy": "reverse-column", "step_size": 4}
        request = {
            "op": "publish_execute",
            "collection": str(uuid4()),
            "operation": str(uuid4()),
            "revision": 0,
            "frame": frame_with("Heart"),
        }
        publication = asyncio.create_task(
            note.publication(
                request, ACTOR, check, activity_source="rotation", rotation_options=options
            )
        )
        await entered.wait()
        publication.cancel()
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await publication
        self.assertEqual((await note.snapshot())["rotation_transition"], options)
        self.assertNotIn("rotation_transition", store.data)
        self.assertNotIn("rotation_transition", await NotePlayground(store).snapshot())
        await publish_frame(note, 1, frame_with("A"))
        self.assertNotIn("rotation_transition", await note.snapshot())

    async def test_browser_publication_rechecks_admin_before_commit(self):
        root = Path(__file__).parents[1] / "custom_components/vestahome"
        lease = production_body(root / "library_websocket.py", "_RequestLease", {})
        path = root / "note_playground_websocket.py"
        namespace = {
            "__package__": "custom_components.vestahome",
            "_RequestLease": lease,
            "_DATA_KEY": "note",
            "_LEASE": "lease",
            "capture_native_publication_context": capture_native_publication_context,
            "native_virtual_note_publication": native_virtual_note_publication,
            "identity": identity,
            "TARGET_ID": TARGET_ID,
            "HistoryError": HistoryError,
            "NoteMessage": NoteMessage,
            "NoteMessageFormatError": NoteMessageFormatError,
        }
        production_body(path, "_note_request", namespace)
        send = production_body(path, "note_send", namespace)
        current = production_body(path, "note_current", namespace)
        entered, release = asyncio.Event(), asyncio.Event()

        class HeldStore(MemoryStore):
            async def async_load(self):
                entered.set()
                await release.wait()
                return await super().async_load()

        store = HeldStore()
        note = NotePlayground(store)
        replies = []
        connection = SimpleNamespace(
            user=SimpleNamespace(is_admin=True, id="admin"),
            subscriptions={},
            send_result=lambda *args: replies.append(("result", args)),
            send_error=lambda *args: replies.append(("error", args)),
        )
        hass = SimpleNamespace(
            data={"note": note},
            auth=SimpleNamespace(
                async_get_refresh_token=lambda _token: SimpleNamespace(token_type="normal")
            ),
        )
        target = {"id": 1, "type": "vestahome/current", "product": "Note", "entry_id": TARGET_ID}
        command = target | {
            "type": "vestahome/send",
            "operation": str(uuid4()),
            "revision": 0,
            "message": frame_with("A").to_json(),
        }
        await current(hass, connection, target | {"entry_id": "flagship"})
        await send(hass, connection, command | {"message": LogicalMessage.blank().to_json()})
        self.assertEqual([result[1][1] for result in replies], ["invalid_request", "invalid_note"])
        replies.clear()
        task = asyncio.create_task(send(hass, connection, command))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            connection.user.is_admin = False
        finally:
            release.set()
        await task
        self.assertEqual(replies[0][0], "error")
        self.assertEqual(replies[0][1][1], "unauthorized")
        self.assertIsNone(store.data)
        self.assertEqual(connection.subscriptions, {})
        connection.user.is_admin = True
        profile = {"appearance": "White", "area_id": "office"}
        profiled = await note.set_preferences(0, profile=profile)
        command["revision"] = profiled["revision"]
        entered.clear()
        release.clear()
        observation = asyncio.create_task(current(hass, connection, target))
        async with asyncio.timeout(2):
            await entered.wait()
        publication = asyncio.create_task(send(hass, connection, command | {"id": 2}))
        await asyncio.sleep(0)
        self.assertEqual(len(connection.subscriptions), 2)
        release.set()
        await asyncio.gather(observation, publication)
        committed = replies[-1][1][1]
        self.assertTrue(committed["receipt"]["committed"])
        self.assertEqual(committed["profile"], profile)
        await current(hass, connection, target)
        self.assertEqual(replies[-1][1][1]["frame"], frame_with("A").to_data())
        lookup = target | {"operation": command["operation"]}
        await current(hass, connection, lookup)
        self.assertEqual(replies[-1][1][1], committed)
        connection.user = SimpleNamespace(is_admin=True, id="other-admin")
        await current(hass, connection, lookup)
        self.assertIsNone(replies[-1][1][1]["receipt"])
        self.assertEqual(store.data["revision"], 2)

    async def test_shared_schedule_request_keeps_note_revision_and_commit_admission(self):
        store = MemoryStore()
        note = NotePlayground(store)
        scheduled = await note.change_schedule(
            0,
            "create",
            datetime(2026, 12, 1, tzinfo=UTC),
            local="2026-12-02T08:00",
            repeat="once",
            timezone="UTC",
            proposed=NoteMessage.blank(),
        )
        row_id = scheduled["entries"][0]["id"]
        change = dict(
            op="delete",
            store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID,
            generation="1",
            id=row_id,
            confirm=True,
            request_id=str(uuid4()),
        )
        request = {"product": "Note", **change}
        original = dict(
            product="Note",
            op="original",
            store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID,
            operation=change["request_id"],
        )

        async def call(payload, admission=lambda: None, *, user_id="admin"):
            return await execute_note_schedule(note, payload, "UTC", admission, actor_id=user_id)

        checks = 0

        def check():
            nonlocal checks
            checks += 1
            if checks == 2:
                raise ScheduleError("blocked")

        with self.assertRaisesRegex(ScheduleError, "blocked"):
            await call(request, check)
        self.assertEqual(await note.schedules(), scheduled)
        self.assertIsNone((await call(original))["receipt"])
        for invalid in (
            original | {"operation": "not-a-uuid"},
            original | {"store_id": str(uuid4())},
            original | {"generation": "1"},
        ):
            with (
                self.subTest(fields=invalid),
                self.assertRaisesRegex(ScheduleError, "invalid_schedule_request"),
            ):
                await call(invalid)
        with self.assertRaisesRegex(ScheduleError, "stale_schedules"):
            await call(request | {"generation": "0"})
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_request"):
            await call(request | {"confirm": False})
        result = await call(request)
        self.assertEqual(result["entries"], [])
        self.assertEqual(result["revision"], 2)
        note = NotePlayground(store)
        await note.set_preferences(2, visible=False)
        recovered = await call(original)
        self.assertEqual(recovered["revision"], 3)
        self.assertEqual(recovered["receipt"], {"request_id": change["request_id"], "revision": 2})
        self.assertIsNone((await call(original, user_id="different-admin"))["receipt"])
        with self.assertRaisesRegex(ScheduleError, "schedule_action_pending"):
            await call(request)

    async def test_retired_authority_discards_replies_and_can_recover_committed_original(self):
        store = MemoryStore()
        note = NotePlayground(store)
        collection, operation = str(uuid4()), str(uuid4())
        frame = frame_with("Heart")
        publish = dict(
            op="publish_execute",
            collection=collection,
            operation=operation,
            revision=0,
            frame=frame,
        )
        lookup = dict(op="publish_original", collection=collection, operation=operation)

        async def denied():
            raise PermissionError("Synthetic retired authority.")

        async def allowed():
            pass

        async def retire_after_commit():
            if store.data is not None:
                await denied()

        with self.assertRaises(PermissionError):
            await note.publication(publish, ACTOR, denied)
        self.assertIsNone(store.data)
        with self.assertRaises(PermissionError):
            await note.publication(publish, ACTOR, retire_after_commit)
        committed = copy.deepcopy(store.data)
        self.assertEqual(await note.read(), (frame, 1))

        checks = 0

        async def retire_during_lookup():
            nonlocal checks
            checks += 1
            if checks == 2:
                await denied()

        with self.assertRaises(PermissionError):
            await note.publication(lookup, ACTOR, retire_during_lookup)
        self.assertEqual(store.data, committed)
        reopened = NotePlayground(store)
        self.assertIsNone((await reopened.publication(lookup, OTHER_ACTOR, allowed))["receipt"])
        recovered = await reopened.publication(lookup, ACTOR, allowed)
        self.assertTrue(recovered["receipt"]["committed"])
        self.assertEqual(recovered["frame"], frame.to_data())
        self.assertEqual(store.data, committed)

    async def test_hidden_schedules_survive_reopen_and_resume_without_replaying(self):
        now = datetime(2026, 12, 1, 12, tzinfo=UTC)
        later = datetime(2026, 12, 2, 12, tzinfo=UTC)
        frame = frame_with("Heart")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "note.json"
            owner = NotePlayground(FileStore(path))
            with self.assertRaises(ScheduleError):
                await owner.change_schedule(
                    0,
                    "create",
                    now,
                    local="2026-12-01T12:01",
                    repeat="once",
                    timezone="UTC",
                    proposed=LogicalMessage.blank(),
                )
            rows = await owner.change_schedule(
                0,
                "create",
                now,
                local="2026-12-01T12:01",
                repeat="once",
                timezone="UTC",
                proposed=frame,
            )
            once = rows["entries"][0]["id"]
            rows = await owner.change_schedule(
                rows["revision"],
                "create",
                now,
                local="2026-12-01T12:02",
                repeat="daily",
                timezone="UTC",
                proposed=frame_with("B"),
            )
            daily = rows["entries"][1]["id"]
            hidden = await owner.set_preferences(rows["revision"], visible=False)
            reopened = NotePlayground(FileStore(path))
            await reopened.dispatch_schedules(later)
            with self.assertRaises(ScheduleError):
                await reopened.change_schedule(
                    hidden["revision"],
                    "edit",
                    later,
                    row_id=once,
                    local="2026-12-02T12:01",
                    repeat="once",
                )
            with self.assertRaises(ScheduleError):
                await reopened.change_schedule(hidden["revision"], "resume", later, row_id=once)
            shown = await reopened.set_preferences(hidden["revision"], visible=True)
            await reopened.dispatch_schedules(later)
            self.assertEqual(
                {row["state"] for row in (await reopened.schedules())["entries"]}, {"paused"}
            )
            self.assertEqual((await reopened.read())[0], NoteMessage.blank())
            edit = await reopened.change_schedule(
                shown["revision"],
                "edit",
                later,
                row_id=daily,
                local="2026-12-02T12:02",
                repeat="daily",
            )
            self.assertEqual(
                next(row for row in edit["entries"] if row["id"] == daily)["state"], "paused"
            )
            shown["revision"] = edit["revision"]
            with self.assertRaises(ScheduleError):
                await reopened.change_schedule(shown["revision"], "resume", later, row_id=once)
            resumed = await reopened.change_schedule(
                shown["revision"], "resume", later, row_id=once, local="2026-12-02T12:01"
            )
            resumed = await reopened.change_schedule(
                resumed["revision"], "resume", later, row_id=daily
            )
            self.assertEqual(
                {row["local"] for row in resumed["entries"]},
                {"2026-12-02T12:01", "2026-12-02T12:02"},
            )
            await reopened.dispatch_schedules(datetime(2026, 12, 2, 12, 1, tzinfo=UTC))
            self.assertEqual((await reopened.read())[0], frame)
            await reopened.dispatch_schedules(datetime(2026, 12, 2, 12, 2, tzinfo=UTC))
            self.assertEqual((await reopened.read())[0], frame_with("B"))
            self.assertEqual(
                (await reopened.schedules())["entries"][0]["local"], "2026-12-03T12:02"
            )
            tampered = json.loads(path.read_text())
            tampered["schedules"][0]["message"]["product"] = "Flagship"
            path.write_text(json.dumps(tampered))
            with self.assertRaises(ScheduleError):
                await NotePlayground(FileStore(path)).dispatch_schedules(
                    datetime(2026, 12, 3, 12, 2, tzinfo=UTC)
                )

    async def test_publication_is_durable_and_isolated(self):
        storage = MemoryStore()
        note = NotePlayground(storage)
        independent = NotePlayground(MemoryStore())
        expected = frame_with("Heart")
        self.assertEqual(await note.read(), (NoteMessage.blank(), 0))
        self.assertEqual(await publish_frame(note, 0, expected), (expected, 1, True))
        self.assertEqual(await NotePlayground(storage).read(), (expected, 1))
        self.assertEqual(await independent.read(), (NoteMessage.blank(), 0))
        self.assertEqual(NoteMessage.from_json(expected.to_json()), expected)
        with self.assertRaises(ValueError):
            await publish_frame(note, 1, LogicalMessage.blank())
        with self.assertRaises(ValueError):
            NoteMessage.from_json(LogicalMessage.blank().to_json())

    async def test_profile_is_durable_and_checked_against_reviewed_revision(self):
        storage = MemoryStore()
        note = NotePlayground(storage)
        frame = frame_with("Heart")
        await publish_frame(note, 0, frame)
        profile = {"appearance": "White", "area_id": "office"}
        saved = await note.set_preferences(1, profile=profile)
        self.assertTrue(saved["committed"])
        self.assertEqual(saved["revision"], 2)
        reopened = NotePlayground(storage)
        self.assertEqual(await reopened.read(), (frame, 2))
        self.assertEqual((await reopened.snapshot())["profile"], profile)
        stale = await reopened.set_preferences(1, profile={"appearance": "Black", "area_id": None})
        self.assertFalse(stale["committed"])
        self.assertEqual(stale["profile"], profile)

    async def test_appearance_can_preserve_a_deleted_area_but_cannot_select_one(self):
        note = NotePlayground(MemoryStore())
        await note.set_preferences(0, profile={"appearance": "White", "area_id": "removed"})

        def reject_missing_area(area):
            if area is not None:
                raise ValueError("Area is unavailable.")

        same_area = await note.set_preferences(
            1,
            profile={"appearance": "Black", "area_id": "removed"},
            admit_area_change=reject_missing_area,
        )
        self.assertTrue(same_area["committed"])
        self.assertEqual(same_area["profile"], {"appearance": "Black", "area_id": "removed"})
        with self.assertRaisesRegex(ValueError, "Area is unavailable"):
            await note.set_preferences(
                2,
                profile={"appearance": "White", "area_id": "also-removed"},
                admit_area_change=reject_missing_area,
            )
        self.assertEqual((await note.snapshot())["revision"], 2)
        cleared = await note.set_preferences(
            2,
            profile={"appearance": "Black", "area_id": None},
            admit_area_change=reject_missing_area,
        )
        self.assertIsNone(cleared["profile"]["area_id"])

    async def test_conflicting_writes_serialize_and_failed_write_leaves_note_intact(self):
        storage = MemoryStore()
        note = NotePlayground(storage)
        left, right = frame_with("A"), frame_with("B")
        writes = await asyncio.gather(publish_frame(note, 0, left), publish_frame(note, 0, right))
        self.assertEqual(writes, [(left, 1, True), (left, 1, False)])
        storage.reject_save = True
        with self.assertRaises(OSError):
            await publish_frame(note, 1, right)
        self.assertEqual(await note.read(), (left, 1))

    async def test_visibility_clears_favorite_durably_and_stale_favorite_cannot_restore_it(self):
        storage = MemoryStore()
        note = NotePlayground(storage)
        initial = await note.snapshot()
        self.assertTrue(initial["visible"])
        self.assertFalse(initial["favorite"])
        favorite = await note.set_preferences(0, favorite=True)
        self.assertTrue(favorite["favorite"])
        hidden = await note.set_preferences(favorite["revision"], visible=False)
        self.assertFalse(hidden["visible"])
        self.assertFalse(hidden["favorite"])
        reopened = NotePlayground(storage)
        self.assertEqual(
            await reopened.snapshot(),
            {key: value for key, value in hidden.items() if key != "committed"},
        )
        attempted = await reopened.set_preferences(favorite["revision"], favorite=True)
        self.assertFalse(attempted["committed"])
        self.assertFalse(
            (await reopened.set_preferences(hidden["revision"], favorite=True))["committed"]
        )
        with self.assertRaisesRegex(ValueError, "hidden"):
            await publish_frame(reopened, hidden["revision"], frame_with("A"))
        shown = await reopened.set_preferences(hidden["revision"], visible=True)
        self.assertTrue(shown["visible"])
        self.assertFalse(shown["favorite"])
        self.assertEqual(reopened.startup_visibility_revision, hidden["revision"])
        restarted = NotePlayground(storage)
        await restarted.snapshot()
        self.assertEqual(restarted.startup_visibility_revision, hidden["revision"])

    async def test_paired_favorite_is_typed_exact_and_never_captures_history(self):
        collection, operation = str(uuid4()), str(uuid4())
        admission_lost = False

        class TransactionalStore(MemoryStore):
            async def async_save_with_history(self, data, captures, *, before_commit=None):
                self_test.assertEqual(captures, ())
                if before_commit is not None:
                    before_commit()
                await self.async_save(data)

        def commit():
            if admission_lost:
                raise PermissionError("synthetic revoked administrator")

        async def check():
            pass

        def request(op, **fields):
            return parse(
                json.dumps(
                    dict(
                        version=2,
                        op=op,
                        collection=collection,
                        operation=operation,
                        product="Note",
                        target=TARGET_ID,
                        **fields,
                    )
                )
            )

        self_test = self
        storage = TransactionalStore()
        note = NotePlayground(storage)
        update = request("board_settings_update", revision="0", favorite=True)
        original = request("board_settings_original")
        admission_lost = True
        with self.assertRaises(PermissionError):
            await note.publication(update, ACTOR, check, before_commit=commit)
        self.assertIsNone((await note.publication(original, ACTOR, check))["receipt"])
        self.assertFalse((await note.snapshot())["favorite"])
        admission_lost = False
        applied = await note.publication(update, ACTOR, check, before_commit=commit)
        self.assertTrue(applied["favorite"])
        self.assertEqual(applied["revision"], 1)
        self.assertTrue(applied["receipt"]["committed"])
        reopened = NotePlayground(storage)
        self.assertEqual(await reopened.publication(original, ACTOR, check), applied)
        self.assertIsNone((await reopened.publication(original, OTHER_ACTOR, check))["receipt"])
        with self.assertRaises(ValueError):
            await reopened.publication(original | {"op": "publish_original"}, ACTOR, check)
        hidden = await reopened.set_preferences(1, visible=False)
        self.assertFalse(hidden["favorite"])
        self.assertEqual(
            (await reopened.publication(original, ACTOR, check))["receipt"], applied["receipt"]
        )
        operation = str(uuid4())
        late = await reopened.publication(
            request("board_settings_update", revision="1", favorite=True),
            ACTOR,
            check,
            before_commit=commit,
        )
        self.assertFalse(late["receipt"]["committed"])
        self.assertFalse(late["favorite"])

    async def test_native_note_recovers_committed_original_after_lost_reply_and_later_update(self):
        collection, operation = str(uuid4()), str(uuid4())

        async def check():
            return None

        proposed = frame_with("Heart")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "note.json"
            note = NotePlayground(FileStore(path))
            self.assertEqual(
                await publish_frame(note, 0, frame_with("A")), (frame_with("A"), 1, True)
            )
            note = NotePlayground(FileStore(path))
            current = await note.snapshot()
            self.assertEqual(current["frame"], frame_with("A").to_data())
            publish = dict(
                op="publish_execute",
                operation=operation,
                collection=collection,
                revision=1,
                frame=proposed,
            )
            await note.publication(publish, ACTOR, check)  # Deliberately lose the reply.
            reopened = NotePlayground(FileStore(path))
            self.assertEqual(await reopened.read(), (proposed, 2))
            await publish_frame(reopened, 2, frame_with("B"))
            original = dict(op="publish_original", operation=operation, collection=collection)
            result = await reopened.publication(original, ACTOR, check)
            self.assertEqual(
                result["receipt"],
                {
                    "expected": 1,
                    "revision": 2,
                    "committed": True,
                    "fingerprint": hashlib.sha256(proposed.to_json().encode()).hexdigest(),
                },
            )
            self.assertEqual((result["frame"], result["revision"]), (frame_with("B").to_data(), 3))
            self.assertIsNone((await reopened.publication(original, OTHER_ACTOR, check))["receipt"])
            self.assertEqual(await reopened.publication(publish, ACTOR, check), result)
            stale = publish | {"operation": str(uuid4()), "revision": 1}
            self.assertFalse(
                (await reopened.publication(stale, ACTOR, check))["receipt"]["committed"]
            )
            self.assertEqual(await reopened.read(), (frame_with("B"), 3))

    def test_owned_gateway_rejects_legacy_note_publication_requests(self):
        identity = dict(
            version=2,
            collection=str(uuid4()),
            operation=str(uuid4()),
            product="Note",
            target=TARGET_ID,
        )
        for request in (
            dict(op="publish_original", **identity),
            dict(
                op="publish_execute",
                revision="0",
                frame=frame_with("Heart").to_data(),
                permit=str(uuid4()),
                confirmed=False,
                **identity,
            ),
        ):
            with self.subTest(op=request["op"]), self.assertRaises(LibraryError):
                parse(json.dumps(request))

    async def test_revocation_at_admission_leaves_state_and_original_unchanged(self):
        note = NotePlayground(MemoryStore())
        collection, operation = str(uuid4()), str(uuid4())
        request = dict(
            op="publish_execute",
            collection=collection,
            operation=operation,
            revision=0,
            frame=frame_with("Heart"),
        )

        async def revoked():
            raise PermissionError

        with self.assertRaises(PermissionError):
            await note.publication(request, ACTOR, revoked)
        self.assertEqual(await note.read(), (NoteMessage.blank(), 0))

    async def test_expired_paired_receipt_does_not_change_the_current_frame(self):
        note = NotePlayground(MemoryStore())
        collection = str(uuid4())
        operations = [str(uuid4()) for _ in range(257)]

        async def check():
            return None

        for revision, operation in enumerate(operations):
            frame = frame_with("Heart" if revision % 2 else "A")
            result = await note.publication(
                dict(
                    op="publish_execute",
                    collection=collection,
                    operation=operation,
                    revision=revision,
                    frame=frame,
                ),
                ACTOR,
                check,
            )
            self.assertTrue(result["receipt"]["committed"])

        async def lookup(operation):
            return await note.publication(
                dict(op="publish_original", collection=collection, operation=operation),
                ACTOR,
                check,
            )

        expired = await lookup(operations[0])
        retained = await lookup(operations[1])
        self.assertIsNone(expired["receipt"])
        self.assertEqual(retained["receipt"]["revision"], 2)
        self.assertEqual(expired["revision"], 257)
        self.assertEqual(expired["frame"], frame_with("A").to_data())
        self.assertEqual(await note.read(), (frame_with("A"), 257))

    async def test_malformed_receipt_refuses_recovery_without_replacing_storage(self):
        collection, operation = str(uuid4()), str(uuid4())
        store = MemoryStore()
        note = NotePlayground(store)
        frame = frame_with("Heart")

        async def check():
            return None

        await note.publication(
            dict(
                op="publish_execute",
                collection=collection,
                operation=operation,
                revision=0,
                frame=frame,
            ),
            ACTOR,
            check,
        )
        checkpoint = copy.deepcopy(store.data)
        lookup = dict(op="publish_original", collection=collection, operation=operation)
        receipt = checkpoint["receipts"][0]
        invalid = (
            [receipt, receipt],
            [receipt | {"owner": ["bad", collection, operation]}],
            [receipt | {"owner": [ACTOR, collection, "bad"]}],
            [receipt | {"committed": False, "expected": 1}],
            [receipt | {"revision": 2}],
            [receipt | {"fingerprint": "f" * 64}],
            [receipt, receipt | {"owner": [OTHER_ACTOR, collection, operation]}],
        )
        for index, damaged in enumerate(invalid):
            with self.subTest(case=index):
                store.data = copy.deepcopy(checkpoint | {"receipts": damaged})
                before = copy.deepcopy(store.data)
                with self.assertRaises(ValueError):
                    await NotePlayground(store).publication(lookup, ACTOR, check)
                self.assertEqual(store.data, before)
        store.data = checkpoint
        result = await NotePlayground(store).publication(lookup, ACTOR, check)
        self.assertTrue(result["receipt"]["committed"])
        self.assertEqual(result["frame"], frame.to_data())
