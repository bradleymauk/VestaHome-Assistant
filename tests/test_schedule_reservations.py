"""Competing virtual Note Board and Rotation writes on a disposable publication database."""

import asyncio
import json
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import content_backup
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.scheduling import ScheduleError, default_quiet
from custom_components.vestahome.history_installation import PUBLICATION_DATABASE
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.schedule_rows import RECEIPT_LIMIT
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.schedule_wire import dispatch
from tests.note_history_fixture import bind_seeded_note_partition
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_note_playground import ACTOR, frame_with
from tests.test_scheduling import NOW, definition, original_reference, request

SLOT = "2026-10-19T12:01"


def rotation_fields():
    rotation = BoardRotation(
        tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, NoteMessage.blank()) for _ in range(2))
    )
    return definition(SLOT, target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID) | {"message": encode(rotation)}


def stored_payloads(store):
    with closing(store._connect(readonly=True)) as connection:
        return dict(
            connection.execute(
                "SELECT payload,'definition' FROM schedule_definitions "
                "UNION ALL SELECT payload,'original' FROM schedule_originals"
            )
        )


@contextmanager
def count_decodes(payloads):
    loads = json.loads
    counts = Counter()

    def count(payload, **kwargs):
        if isinstance(payload, str) and payload in payloads:
            counts[payloads[payload]] += 1
        return loads(payload, **kwargs)

    with patch.object(json, "loads", count):
        yield counts


class ScheduleReservationTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    def setUp(self):
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=2))

    async def execute(self, call, *args, **kwargs):
        task = self.pool.submit(call, *args, **kwargs)
        async with asyncio.timeout(30):
            while not task.done():
                await asyncio.sleep(0.001)
        return task.result()

    async def test_concurrent_creates(self):
        await self.contend("create")

    async def test_concurrent_edits(self):
        await self.contend("edit")

    async def test_concurrent_resumes(self):
        await self.contend("resume")

    async def contend(self, action):
        for board_first in (True, False):
            with self.subTest(board_first=board_first), TemporaryDirectory() as root:
                await self.race(Path(root), action, board_first)

    async def race(self, root, action, board_first):
        source = root / "source"
        await self.execute(InstallationRepository(source / "library.sqlite3").validate_startup)
        store = ScheduleStore(source / PUBLICATION_DATABASE)
        state = await self.execute(store.initialize)
        history = await self.execute(lambda: store.history.repository)
        adapter = NoteHistoryStore(history, store, execute=self.execute)
        await self.execute(adapter.initialize_note_target)
        note = NotePlayground(adapter)
        board_id, rotation_id = str(uuid4()), str(uuid4())
        fields = rotation_fields()
        if action != "create":
            await self.execute(
                store.mutate,
                request(state, id=rotation_id, definition=fields | {"local": "2026-10-19T12:02"}),
                NOW,
                "UTC",
            )
            await note.change_schedule(
                0,
                "create",
                NOW,
                row_id=board_id,
                local="2026-10-19T12:03",
                repeat="once",
                timezone="UTC",
                proposed=frame_with("A"),
            )
            if action == "resume":
                for visible in (False, True):
                    revision = (await note.snapshot())["revision"]
                    await note.set_preferences(revision, visible=visible)

        before = await self.execute(store.snapshot)
        revision = (await note.schedules())["revision"]
        operation = ACTOR, str(uuid4())
        board = partial(
            note.change_schedule,
            revision,
            action,
            NOW,
            row_id=board_id,
            operation=operation,
            local=SLOT,
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A") if action == "create" else None,
        )
        payload = request(before, action, id=rotation_id)
        if action == "resume":
            payload.update(local=SLOT, revision=before["entries"][0]["revision"])
        else:
            payload.update(definition=fields)
        rotate = partial(self.execute, store.mutate, payload, NOW, "UTC", is_visible=lambda _: True)
        first, second = (board, rotate) if board_first else (rotate, board)

        def abort():
            raise ScheduleError("rollback")

        with self.assertRaisesRegex(ScheduleError, "rollback"):
            await first(before_commit=abort)
        self.assertEqual(await self.execute(ScheduleStore(store.path).snapshot), before)
        self.assertEqual((await note.schedules())["revision"], revision)

        rejected = await self.lose_winning_reply(
            history, history if board_first else store, first, second
        )
        self.assertEqual(rejected, "stale_schedules" if board_first else "note_schedule_conflict")

        reopened = ScheduleStore(store.path)
        after = await self.execute(reopened.snapshot)
        self.assertEqual(after["generation"], before["generation"] + 1)
        occupied = [
            row["id"]
            for row in after["entries"] + after.get("note_entries", [])
            if row["state"] == "active" and row["local"] == SLOT
        ]
        self.assertEqual(occupied, [board_id if board_first else rotation_id])
        untouched = "entries" if board_first else "note_entries"
        self.assertEqual(after.get(untouched, []), before.get(untouched, []))
        original = json.loads(
            await self.execute(dispatch, reopened, json.dumps(original_reference(payload)), "UTC")
        )
        self.assertEqual(original["operation_id"], payload["request_id"])
        self.assertEqual(original["original_outcome"], None if board_first else "committed")
        if board_first:
            self.assertEqual(after["receipts"], before["receipts"])
            payload.update(generation=str(after["generation"]), request_id=str(uuid4()))
            with self.assertRaisesRegex(ScheduleError, "schedule_conflict"):
                await rotate()

        repository = await self.execute(lambda: reopened.history.repository)
        recovered = NotePlayground(NoteHistoryStore(repository, reopened, execute=self.execute))
        original = await recovered.schedule_original(*operation)
        self.assertEqual(
            original["receipt"],
            {"request_id": operation[1], "revision": revision + 1} if board_first else None,
        )
        if board_first:
            with self.assertRaisesRegex(ScheduleError, "schedule_action_pending"):
                await board()
        else:
            self.assertEqual(after["receipts"][-1]["id"], payload["request_id"])
            retry = await self.execute(reopened.mutate, payload, NOW, "UTC")
            self.assertEqual(retry["generation"], after["generation"])
        self.assertEqual(await self.execute(reopened.snapshot), after)
        self.assertEqual((await recovered.read())[0], NoteMessage.blank())
        self.assertFalse((await self.execute(repository.list_metadata))[1])

        archive = root / "backup"
        sealed = await self.execute(content_backup.backup, source, archive)
        self.assertEqual(await self.execute(content_backup.validate_backup, archive), sealed)
        self.assertEqual(
            await self.execute(ScheduleStore(archive / PUBLICATION_DATABASE).snapshot), after
        )

    async def lose_winning_reply(self, history, owner, first, second):
        # Hold the winner inside its transaction until the other writer attempts
        # BEGIN IMMEDIATE. Both requests use the same previously reviewed state.
        held, contending = Event(), Event()
        connect = history._connect

        def observe(*, readonly):
            connection = connect(readonly=readonly)
            if not readonly:
                connection.set_trace_callback(
                    lambda sql: contending.set() if sql == "BEGIN IMMEDIATE" else None
                )
            return connection

        def hold():
            held.set()
            self.assertTrue(contending.wait(5))

        with patch.object(owner, "_after_commit", side_effect=ScheduleError("lost_reply")):
            winner = asyncio.create_task(first(before_commit=hold))
            async with asyncio.timeout(10):
                while not held.is_set() and not winner.done():
                    await asyncio.sleep(0.001)
            with patch.object(history, "_connect", side_effect=observe):
                lost, rejected = await asyncio.gather(winner, second(), return_exceptions=True)
        self.assertIsInstance(lost, ScheduleError)
        self.assertEqual(lost.code, "lost_reply")
        self.assertIsInstance(rejected, ScheduleError)
        return rejected.code

    async def test_mutations_skip_unrelated_definitions_and_originals(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        store = ScheduleStore(root / PUBLICATION_DATABASE)
        context = dict(collection=str(uuid4()), executor=str(uuid4()), zone="UTC")
        state = await self.execute(store.initialize, connected=context, quiet=default_quiet())
        history = await self.execute(lambda: store.history.repository)
        adapter = NoteHistoryStore(history, store, execute=self.execute)
        await self.execute(adapter.initialize_note_target)
        note = NotePlayground(adapter)

        def own(entry):
            entry["ownership"] = dict(
                group=None, creator=None, authorized_by=None, approval=None, private=False
            )

        async def mutate(command):
            return await self.execute(
                store.mutate,
                command,
                NOW,
                "UTC",
                authorize=lambda value: self.assertEqual(value["connected"], context),
                decorate=own,
            )

        for fields in (definition(), rotation_fields()):
            state = await mutate(request(state, id=str(uuid4()), actor=ACTOR, definition=fields))
        await note.change_schedule(
            0,
            "create",
            NOW,
            operation=(ACTOR, str(uuid4())),
            local="2026-10-19T12:02",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("B"),
        )
        # Match exact persisted bodies, excluding occurrence headers, manifest and Current.
        unrelated = await self.execute(stored_payloads, store)
        with count_decodes(unrelated) as full:
            before = await self.execute(store.snapshot)
        self.assertEqual(full, {"definition": 3, "original": 3})

        fields = definition("2026-10-19T12:03")
        fields["message"]["bits"][0][0] = "A"
        entry = str(uuid4())
        create = request(before, id=entry, actor=ACTOR, definition=fields)
        with count_decodes(unrelated) as created:
            state = await mutate(create)
        retime = request(
            state,
            "retime",
            id=entry,
            actor=ACTOR,
            revision=1,
            timing=dict(target_id="synthetic", local="2026-10-19T12:04", repeat="once"),
        )
        with count_decodes(unrelated) as retimed:
            await mutate(retime)

        board_id = str(uuid4())
        change = partial(note.change_schedule, row_id=board_id, timezone="UTC", repeat="once")
        with count_decodes(unrelated) as added:
            result = await change(
                1,
                "create",
                NOW,
                operation=(ACTOR, str(uuid4())),
                local="2026-10-19T12:03",
                proposed=frame_with("C"),
            )
        with count_decodes(unrelated) as edited:
            await change(
                result["revision"],
                "edit",
                NOW,
                operation=(ACTOR, str(uuid4())),
                local="2026-10-19T12:04",
            )
        for action, counts in (
            ("create", created),
            ("retime", retimed),
            ("note_create", added),
            ("note_edit", edited),
        ):
            with self.subTest(action=action):
                self.assertEqual(counts, {})

        reopened = ScheduleStore(store.path)
        after = await self.execute(reopened.snapshot)
        for group in ("entries", "receipts", "note_entries", "note_receipts"):
            self.assertEqual(after[group][: len(before[group])], before[group])
        for group in ("entries", "note_entries"):
            self.assertEqual(after[group][-1]["local"], "2026-10-19T12:04")
        for row, receipt in zip(before["entries"], before["receipts"], strict=True):
            point = await self.execute(
                reopened.read_snapshot, entry=row["id"], original=receipt["id"]
            )
            self.assertEqual(point["entries"], [row])
            self.assertEqual(point["receipts"], [receipt])
        repository = await self.execute(lambda: reopened.history.repository)
        recovered = NotePlayground(NoteHistoryStore(repository, reopened, execute=self.execute))
        receipt = before["note_receipts"][0]
        original = await recovered.schedule_original(ACTOR, receipt["id"])
        self.assertEqual(original["receipt"], {"request_id": receipt["id"], "revision": 1})
        detail = await recovered.schedule_preview(
            original["revision"], before["note_entries"][0]["id"]
        )
        self.assertEqual(detail["frame"], frame_with("B").to_data())

    async def test_each_full_original_list_evicts_only_its_own_oldest_receipt(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        store = ScheduleStore(root / PUBLICATION_DATABASE)
        await self.execute(store.initialize)
        history = await self.execute(lambda: store.history.repository)
        adapter = NoteHistoryStore(history, store, execute=self.execute)
        # Same operation IDs in both partitions must remain independently addressable.
        ids = [str(uuid4()) for _ in range(RECEIPT_LIMIT)]
        regular = [dict(id=key, fingerprint="0" * 64, outcome="committed") for key in ids]
        notes = [
            dict(id=key, actor=ACTOR, outcome="committed", committed_revision=index)
            for index, key in enumerate(ids, start=1)
        ]
        await self.execute(store._run, lambda value: value.update(receipts=regular), write=True)
        await self.execute(
            bind_seeded_note_partition,
            adapter,
            dict(
                frame=NoteMessage.blank().to_data(),
                revision=RECEIPT_LIMIT,
                schedule_revision=RECEIPT_LIMIT,
                schedules=[],
                schedule_receipts=notes,
            ),
        )
        before = await self.execute(store.snapshot)
        rotation = request(before, id=str(uuid4()), definition=rotation_fields())
        await self.execute(store.mutate, rotation, NOW, "UTC")
        first = await self.execute(ScheduleStore(store.path).snapshot)
        self.assertEqual(first["receipts"][:-1], regular[1:])
        self.assertEqual(first["receipts"][-1]["id"], rotation["request_id"])
        self.assertEqual(first["note_receipts"], notes)

        note = NotePlayground(adapter)
        operation = ACTOR, rotation["request_id"]
        await note.change_schedule(
            RECEIPT_LIMIT,
            "create",
            NOW,
            operation=operation,
            local="2026-10-19T12:02",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("A"),
        )
        second = await self.execute(ScheduleStore(store.path).snapshot)
        self.assertEqual(second["receipts"], first["receipts"])
        self.assertEqual(second["note_receipts"][:-1], notes[1:])
        self.assertEqual(second["note_receipts"][-1]["id"], operation[1])
        self.assertIsNone((await note.schedule_original(ACTOR, ids[0]))["receipt"])
        self.assertEqual(
            (await note.schedule_original(*operation))["receipt"]["revision"], RECEIPT_LIMIT + 1
        )
