"""Offline failure and ordering checks for the actual Assistant Note owner."""

import asyncio
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.note_playground import NotePlayground
from tests.schedule_due_fixture import review_due, target_change
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import FileStore, frame_with, publish_frame
from tests.test_scheduling import synthetic_clock

BEFORE = datetime(2026, 12, 1, 12, tzinfo=UTC)
DUE = BEFORE + timedelta(minutes=1)


class ControlledStore(FileStore):
    def __init__(self, path):
        super().__init__(path)
        self.reject = False
        self.lose_reply = False
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.release.set()

    async def async_save(self, data):
        self.entered.set()
        await self.release.wait()
        if self.reject:
            raise OSError("synthetic precommit failure")
        temporary = self.path.with_suffix(".tmp")
        await FileStore(temporary).async_save(data)
        temporary.replace(self.path)
        if self.lose_reply:
            raise OSError("synthetic lost commit response")


class NoteScheduleFailureTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    async def create(self, store, *, repeat="daily"):
        note = NotePlayground(store)
        await publish_frame(note, 0, frame_with("A"))
        await target_change(
            note,
            (await note.schedules())["revision"],
            "create",
            BEFORE,
            local="2026-12-01T12:01",
            repeat=repeat,
            timezone="UTC",
            proposed=frame_with("Heart"),
        )
        return note

    async def test_precommit_failure_keeps_both_and_lost_commit_response_cannot_replay(self):
        storage = ControlledStore(self.root / "note.json")
        note = await self.create(storage)
        before = storage.path.read_bytes()
        storage.reject = True
        with self.assertRaises(OSError):
            await review_due(note, DUE, started=BEFORE)
        self.assertEqual(storage.path.read_bytes(), before)
        reopened = NotePlayground(FileStore(storage.path))
        self.assertEqual((await reopened.read())[0], frame_with("A"))
        self.assertEqual((await reopened.schedules())["entries"][0]["local"], "2026-12-01T12:01")

        storage.reject, storage.lose_reply = False, True
        with self.assertRaises(OSError):
            await review_due(NotePlayground(storage), DUE, started=DUE)
        reopened = NotePlayground(FileStore(storage.path))
        self.assertEqual((await reopened.read())[0], frame_with("Heart"))
        self.assertEqual((await reopened.schedules())["entries"][0]["local"], "2026-12-02T12:01")
        await self.assert_no_replay(reopened, storage.path)

    async def test_reopen_before_at_and_after_due_does_not_replay(self):
        for offset in (-1, 0, 1):
            with self.subTest(seconds=offset):
                path = self.root / f"{offset}.json"
                await self.create(FileStore(path), repeat="once")
                started = DUE + timedelta(seconds=offset)
                owner = NotePlayground(FileStore(path))
                if offset < 0:
                    await review_due(owner, started, started=started)
                    self.assertEqual((await owner.read())[0], frame_with("A"))
                    self.assertEqual((await owner.schedules())["entries"][0]["state"], "active")
                await review_due(owner, max(started, DUE), started=started)
                reopened = NotePlayground(FileStore(path))
                entries = (await reopened.schedules())["entries"]
                if offset > 0:
                    self.assertEqual([row["state"] for row in entries], ["missed"])
                    self.assertEqual((await reopened.read())[0], frame_with("A"))
                else:
                    self.assertEqual(entries, [])
                    self.assertEqual((await reopened.read())[0], frame_with("Heart"))
                await self.assert_no_replay(reopened, path)

    async def test_reschedule_one_off_keeps_identity_and_frame_after_restart(self):
        path = self.root / "missed.json"
        note = await self.create(FileStore(path), repeat="once")
        now = DUE + timedelta(minutes=2)
        await review_due(note, now, started=now)
        page = await note.schedules()
        missed = page["entries"][0]
        self.assertTrue(missed["can_edit"])
        await target_change(
            note,
            page["revision"],
            "edit",
            now,
            row_id=missed["id"],
            local="2026-12-02T12:01",
            repeat="once",
            timezone="UTC",
        )
        reopened = NotePlayground(FileStore(path))
        current = await reopened.schedules()
        row = current["entries"][0]
        self.assertEqual((row["id"], row["state"]), (missed["id"], "active"))
        self.assertNotIn("reason", row)
        detail = await reopened.schedule_preview(current["revision"], row["id"])
        self.assertEqual(detail["frame"], frame_with("Heart").to_data())
        self.assertEqual((await reopened.read())[0], frame_with("A"))

    async def test_hide_and_dispatch_have_one_commit_order(self):
        for hide_first in (True, False):
            with self.subTest(hide_first=hide_first):
                storage = ControlledStore(self.root / f"race-{hide_first}.json")
                note = await self.create(storage)
                revision = (await note.snapshot())["revision"]
                storage.entered.clear()
                storage.release.clear()
                hide = partial(note.set_preferences, revision, visible=False)
                dispatch = partial(review_due, note, DUE, started=BEFORE)
                first, second = (hide, dispatch) if hide_first else (dispatch, hide)
                first_task = asyncio.create_task(first())
                try:
                    await asyncio.wait_for(storage.entered.wait(), 2)
                    second_task = asyncio.create_task(second())
                    await asyncio.sleep(0)
                    self.assertFalse(second_task.done())
                finally:
                    storage.release.set()
                first_result, second_result = await asyncio.gather(first_task, second_task)
                self.assertEqual(
                    (first_result if hide_first else second_result)["committed"], hide_first
                )

                reopened = NotePlayground(FileStore(storage.path))
                snapshot = await reopened.snapshot()
                if (
                    not hide_first
                ):  # The earlier Hide revision was stale. Choose Hide on the fresh state.
                    self.assertTrue(snapshot["visible"])
                    await reopened.set_preferences(snapshot["revision"], visible=False)
                expected_local = "2026-12-01T12:01" if hide_first else "2026-12-02T12:01"
                expected_frame = frame_with("A") if hide_first else frame_with("Heart")
                await review_due(reopened, DUE, started=BEFORE)
                self.assertEqual((await reopened.read())[0], expected_frame)
                row = (await reopened.schedules())["entries"][0]
                self.assertEqual((row["state"], row["local"]), ("paused", expected_local))

    async def test_spring_gap_skips_publish_and_keeps_the_weekly_clock(self):
        timezone = synthetic_clock()
        path = self.root / "spring.json"
        first = datetime(2026, 3, 22, 1, 30, tzinfo=UTC)
        owner = NotePlayground(FileStore(path))
        with patch("custom_components.vestahome.domain.scheduling.ZoneInfo", return_value=timezone):
            with self.assertRaisesRegex(ScheduleError, "note_schedule_future_required"):
                await target_change(
                    owner,
                    0,
                    "create",
                    first,
                    local="2026-03-29T01:30",
                    repeat="weekly",
                    timezone=timezone.key,
                    proposed=frame_with("Heart"),
                )
            created = await target_change(
                owner,
                0,
                "create",
                first - timedelta(minutes=1),
                local="2026-03-22T01:30",
                repeat="weekly",
                timezone=timezone.key,
                proposed=frame_with("Heart"),
            )
            await review_due(owner, first, started=first)
            await publish_frame(owner, (await owner.read())[1], frame_with("B"))
            reopened = NotePlayground(FileStore(path))
            await review_due(reopened, datetime(2026, 3, 29, 1, tzinfo=UTC))
            self.assertEqual((await reopened.read())[0], frame_with("B"))
            entries = (await reopened.schedules())["entries"]
            row = next(item for item in entries if item["state"] == "active")
            self.assertEqual(row["local"], "2026-04-05T01:30")
            missed = next(item for item in entries if item["state"] == "missed")
            self.assertEqual(missed["series"], created["entries"][0]["id"])
            self.assertNotEqual(missed["id"], missed["series"])
            self.assertEqual((missed["repeat"], missed["local"]), ("once", "2026-03-29T01:30"))
            self.assertEqual(missed["reason"], "invalid_local_time")
            self.assertEqual(
                (await NotePlayground(FileStore(path)).schedules())["entries"], entries
            )
            next_due = datetime(2026, 4, 5, 0, 30, tzinfo=UTC)
            await review_due(reopened, next_due, started=next_due)
            self.assertEqual((await reopened.read())[0], frame_with("Heart"))

    async def test_fall_fold_publishes_once_and_keeps_only_future_occurrences(self):
        timezone = synthetic_clock()
        first_fold = datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
        with patch("custom_components.vestahome.domain.scheduling.ZoneInfo", return_value=timezone):
            for overdue in (False, True):
                with self.subTest(overdue=overdue):
                    path = self.root / f"fold-{overdue}.json"
                    owner = NotePlayground(FileStore(path))
                    await target_change(
                        owner,
                        0,
                        "create",
                        first_fold - timedelta(days=2),
                        local="2026-10-24T01:30" if overdue else "2026-10-25T01:30",
                        repeat="daily",
                        timezone=timezone.key,
                        proposed=frame_with("Heart"),
                    )
                    if not overdue:
                        await review_due(owner, first_fold - timedelta(seconds=1))
                        self.assertEqual((await owner.read())[1], 1)
                        await review_due(owner, first_fold)
                        self.assertEqual((await owner.read())[0], frame_with("Heart"))
                    await publish_frame(owner, (await owner.read())[1], frame_with("B"))
                    reopened = NotePlayground(FileStore(path))
                    await review_due(reopened, first_fold + timedelta(minutes=45))
                    during = await reopened.schedules()
                    active = next(row for row in during["entries"] if row["state"] == "active")
                    self.assertEqual(active["local"], "2026-10-26T01:30")
                    self.assertEqual(
                        sum(row["state"] == "missed" for row in during["entries"]),
                        2 if overdue else 0,
                    )
                    self.assertEqual((await reopened.read())[0], frame_with("B"))
                    await review_due(reopened, first_fold + timedelta(hours=1))
                    self.assertEqual(await reopened.schedules(), during)
                    self.assertEqual((await reopened.read())[0], frame_with("B"))

    async def test_catch_up_retains_only_newest_misses_and_keeps_schedule_capacity(self):
        path = self.root / "catchup.json"
        owner = await self.create(FileStore(path))
        now = DUE + timedelta(days=125, seconds=1)
        await review_due(owner, now, started=now)
        settled = await owner.schedules()
        active = next(row for row in settled["entries"] if row["state"] == "active")
        missed = sorted(
            (row for row in settled["entries"] if row["state"] == "missed"),
            key=lambda row: row["local"],
        )
        self.assertEqual(len(missed), 100)
        self.assertEqual(missed[0]["local"], (now - timedelta(days=99)).strftime("%Y-%m-%dT%H:%M"))
        self.assertEqual(missed[-1]["local"], now.strftime("%Y-%m-%dT%H:%M"))
        self.assertTrue(all(row["series"] == active["id"] for row in missed))
        self.assertEqual((await owner.read())[0], frame_with("A"))
        reopened = NotePlayground(FileStore(path))
        await review_due(reopened, now, started=now)
        self.assertEqual(await reopened.schedules(), settled)
        self.assertFalse(missed[0]["can_edit"])
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_edit"):
            await target_change(
                reopened,
                settled["revision"],
                "edit",
                now,
                row_id=missed[0]["id"],
                local="2040-12-01T12:01",
                repeat="once",
                timezone="UTC",
            )
        self.assertEqual(await reopened.schedules(), settled)
        with self.assertRaisesRegex(ScheduleError, "note_schedule_not_paused"):
            await target_change(
                reopened, settled["revision"], "resume", now, row_id=missed[0]["id"]
            )
        added = await target_change(
            reopened,
            (await reopened.schedules())["revision"],
            "create",
            now,
            local=(now + timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M"),
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
        )
        self.assertEqual(sum(row["state"] == "active" for row in added["entries"]), 2)

    async def test_converging_schedules_publish_once_and_leave_unrelated_edits_available(self):
        for one_time in (True, False):
            with self.subTest(one_time=one_time):
                path = self.root / f"collision-{one_time}.json"
                store = await self.create(FileStore(path))
                current = await store.schedules()
                daily = current["entries"][0]["id"]
                due = DUE + timedelta(days=1)

                async def add(repeat, local, value, owner=store):
                    return await target_change(
                        owner,
                        (await owner.schedules())["revision"],
                        "create",
                        BEFORE,
                        local=local,
                        repeat=repeat,
                        timezone="UTC",
                        proposed=frame_with(value),
                    )

                scheduled = await add("once" if one_time else "weekly", "2026-12-02T12:01", "B")
                other = next(row["id"] for row in scheduled["entries"] if row["id"] != daily)
                await review_due(store, DUE, started=BEFORE)
                with self.assertRaisesRegex(ScheduleError, "note_schedule_conflict"):
                    await add("once", "2026-12-02T12:01", "C")
                updated = await add("once", "2026-12-02T12:06", "C")
                unrelated = next(
                    row["id"] for row in updated["entries"] if row["id"] not in (daily, other)
                )
                await target_change(store, updated["revision"], "delete", BEFORE, row_id=unrelated)

                reopened = NotePlayground(FileStore(path))
                await review_due(reopened, due, started=due)
                settled = await reopened.schedules()
                other_wins = one_time or other < daily
                frame, revision = await reopened.read()
                self.assertEqual(frame, frame_with("B" if other_wins else "Heart"))
                missed = next(row for row in settled["entries"] if row["state"] == "missed")
                self.assertEqual(missed["reason"], "schedule_conflict")
                self.assertEqual(missed["series"], daily if other_wins else other)
                self.assertEqual(
                    sum(row["state"] == "active" for row in settled["entries"]),
                    1 if one_time else 2,
                )
                await publish_frame(reopened, revision, frame_with("A"))
                repeated = NotePlayground(FileStore(path))
                await review_due(repeated, due + timedelta(seconds=1), started=due)
                self.assertEqual((await repeated.read())[0], frame_with("A"))
                self.assertEqual((await repeated.schedules())["entries"], settled["entries"])

    async def test_admission_rejects_same_instant_in_different_zones(self):
        owner = NotePlayground(FileStore(self.root / "zone-conflict.json"))
        now = datetime(2026, 6, 1, 12, tzinfo=UTC)
        created = await target_change(
            owner,
            0,
            "create",
            now,
            local="2026-06-01T12:01",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A"),
        )
        timezone = synthetic_clock()
        with (
            patch("custom_components.vestahome.domain.scheduling.ZoneInfo", return_value=timezone),
            self.assertRaisesRegex(ScheduleError, "note_schedule_conflict"),
        ):
            await target_change(
                owner,
                created["revision"],
                "create",
                now,
                local="2026-06-01T13:01",
                repeat="once",
                timezone=timezone.key,
                proposed=frame_with("B"),
            )
        self.assertEqual(await owner.schedules(), created)

    async def test_point_preview_retains_captured_frame_and_refuses_a_stale_review(self):
        path = self.root / "review.json"
        store = await self.create(FileStore(path))
        reviewed = await store.schedules()
        row = reviewed["entries"][0]
        self.assertNotIn("frame", row)
        result = await store.schedule_preview(reviewed["revision"], row["id"])
        self.assertEqual(result["frame"], frame_with("Heart").to_data())
        self.assertEqual(result["target_id"], row["target"])
        with self.assertRaisesRegex(ScheduleError, "invalid_note_schedule"):
            await store.schedule_preview(reviewed["revision"], "no-such-row")
        await review_due(store, DUE, started=BEFORE)
        await publish_frame(store, (await store.read())[1], frame_with("B"))
        reopened = NotePlayground(FileStore(path))
        with self.assertRaisesRegex(ScheduleError, "stale_schedules"):
            await reopened.schedule_preview(reviewed["revision"], row["id"])
        with self.assertRaisesRegex(ScheduleError, "stale_schedules"):
            await target_change(reopened, reviewed["revision"], "delete", DUE, row_id=row["id"])
        current = await reopened.schedules()
        self.assertNotEqual(current["entries"][0]["local"], row["local"])
        preview = await reopened.schedule_preview(current["revision"], row["id"])
        self.assertEqual(preview["frame"], result["frame"])
        self.assertEqual((await reopened.read())[0], frame_with("B"))

    async def assert_no_replay(self, note, path):
        frame, revision = await note.read()
        self.assertNotEqual(frame, frame_with("B"))
        await publish_frame(note, revision, frame_with("B"))
        before = path.read_bytes()
        reopened = NotePlayground(FileStore(path))
        await review_due(reopened, DUE + timedelta(seconds=2), started=BEFORE)
        self.assertEqual((await reopened.read())[0], frame_with("B"))
        self.assertEqual(path.read_bytes(), before)
