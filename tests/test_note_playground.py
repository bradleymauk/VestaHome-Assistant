"""Prove isolated publication, persistence and write admission for Playground Assistant Note."""

import asyncio
import copy
import hashlib
import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from custom_components.vestahome.connected_library_wire import parse
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.scheduling import ScheduleError, definition
from custom_components.vestahome.note_playground import NotePlayground
from tests.test_animation_player import SocketFreeTestLoop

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

    async def test_retired_authority_discards_replies_and_can_recover_committed_original(self):
        store = MemoryStore()
        note = NotePlayground(store)
        collection, operation = str(uuid4()), str(uuid4())
        frame = frame_with("Heart")
        publish = dict(
            op="note_pair_publish",
            collection=collection,
            operation=operation,
            revision=0,
            frame=frame,
        )
        lookup = dict(op="note_pair_original", collection=collection, operation=operation)

        async def denied():
            raise PermissionError("Synthetic retired authority.")

        async def allowed():
            pass

        async def retire_after_commit():
            if store.data is not None:
                await denied()

        with self.assertRaises(PermissionError):
            await note.paired(publish, ACTOR, denied)
        self.assertIsNone(store.data)
        with self.assertRaises(PermissionError):
            await note.paired(publish, ACTOR, retire_after_commit)
        committed = copy.deepcopy(store.data)
        self.assertEqual(await note.read(), (frame, 1))

        checks = 0

        async def retire_during_lookup():
            nonlocal checks
            checks += 1
            if checks == 2:
                await denied()

        with self.assertRaises(PermissionError):
            await note.paired(lookup, ACTOR, retire_during_lookup)
        self.assertEqual(store.data, committed)
        reopened = NotePlayground(store)
        self.assertIsNone((await reopened.paired(lookup, OTHER_ACTOR, allowed))["receipt"])
        recovered = await reopened.paired(lookup, ACTOR, allowed)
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
            tampered["schedules"][0]["product"] = "Flagship"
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
        self.assertEqual(await note.publish(0, expected), (expected, 1, True))
        self.assertEqual(await NotePlayground(storage).read(), (expected, 1))
        self.assertEqual(await independent.read(), (NoteMessage.blank(), 0))
        self.assertEqual(NoteMessage.from_json(expected.to_json()), expected)
        with self.assertRaises(ValueError):
            await note.publish(1, LogicalMessage.blank())
        with self.assertRaises(ValueError):
            NoteMessage.from_json(LogicalMessage.blank().to_json())

    async def test_conflicting_writes_serialize_and_failed_write_leaves_note_intact(self):
        storage = MemoryStore()
        note = NotePlayground(storage)
        left, right = frame_with("A"), frame_with("B")
        writes = await asyncio.gather(note.publish(0, left), note.publish(0, right))
        self.assertEqual(writes, [(left, 1, True), (left, 1, False)])
        storage.reject_save = True
        with self.assertRaises(OSError):
            await note.publish(1, right)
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
        self.assertFalse((await reopened.publish(hidden["revision"], frame_with("A")))[2])
        shown = await reopened.set_preferences(hidden["revision"], visible=True)
        self.assertTrue(shown["visible"])
        self.assertFalse(shown["favorite"])

    async def test_paired_wire_recovers_committed_original_after_lost_reply_and_native_update(self):
        collection, operation = str(uuid4()), str(uuid4())

        def request(op, **fields):
            return parse(json.dumps(dict(version=2, op=op, collection=collection, **fields)))

        async def check():
            return None

        proposed = frame_with("Heart")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "note.json"
            note = NotePlayground(FileStore(path))
            self.assertEqual(await note.publish(0, frame_with("A")), (frame_with("A"), 1, True))
            note = NotePlayground(FileStore(path))
            current = await note.paired(request("note_pair_current"), ACTOR, check)
            self.assertEqual(current["frame"], frame_with("A").to_data())
            publish = request(
                "note_pair_publish", operation=operation, revision="1", frame=proposed.to_data()
            )
            await note.paired(publish, ACTOR, check)  # Deliberately lose the reply.
            reopened = NotePlayground(FileStore(path))
            self.assertEqual(await reopened.read(), (proposed, 2))
            await reopened.publish(2, frame_with("B"))
            original = request("note_pair_original", operation=operation)
            result = await reopened.paired(original, ACTOR, check)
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
            self.assertIsNone((await reopened.paired(original, OTHER_ACTOR, check))["receipt"])
            self.assertEqual(await reopened.paired(publish, ACTOR, check), result)
            stale = request(
                "note_pair_publish", operation=str(uuid4()), revision="1", frame=proposed.to_data()
            )
            self.assertFalse((await reopened.paired(stale, ACTOR, check))["receipt"]["committed"])
            self.assertEqual(await reopened.read(), (frame_with("B"), 3))

    async def test_revocation_at_admission_leaves_state_and_original_unchanged(self):
        note = NotePlayground(MemoryStore())
        collection, operation = str(uuid4()), str(uuid4())
        request = dict(
            op="note_pair_publish",
            collection=collection,
            operation=operation,
            revision=0,
            frame=frame_with("Heart"),
        )

        async def revoked():
            raise PermissionError

        with self.assertRaises(PermissionError):
            await note.paired(request, ACTOR, revoked)
        self.assertEqual(await note.read(), (NoteMessage.blank(), 0))

    async def test_expired_paired_receipt_does_not_change_the_current_frame(self):
        note = NotePlayground(MemoryStore())
        collection = str(uuid4())
        operations = [str(uuid4()) for _ in range(257)]

        async def check():
            return None

        for revision, operation in enumerate(operations):
            frame = frame_with("Heart" if revision % 2 else "A")
            result = await note.paired(
                dict(
                    op="note_pair_publish",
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
            return await note.paired(
                dict(op="note_pair_original", collection=collection, operation=operation),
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

        await note.paired(
            dict(
                op="note_pair_publish",
                collection=collection,
                operation=operation,
                revision=0,
                frame=frame,
            ),
            ACTOR,
            check,
        )
        checkpoint = copy.deepcopy(store.data)
        lookup = dict(op="note_pair_original", collection=collection, operation=operation)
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
                    await NotePlayground(store).paired(lookup, ACTOR, check)
                self.assertEqual(store.data, before)
        store.data = checkpoint
        result = await NotePlayground(store).paired(lookup, ACTOR, check)
        self.assertTrue(result["receipt"]["committed"])
        self.assertEqual(result["frame"], frame.to_data())
