"""Synthetic standalone clock/storage/execution tests; no HA, sockets or real waits."""

import asyncio
import hashlib
import io
import json
import sqlite3
import struct
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from custom_components.vestahome import schedule_rows
from custom_components.vestahome.board_settings_store import BoardSettingsStore
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from custom_components.vestahome.domain.board_save import BoardSaveIntent, NativeBoardSettings
from custom_components.vestahome.domain.board_settings import BoardSettings, BoardSettingsError
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import encode as encode_content
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.scheduling import (
    ScheduleError,
    default_quiet,
    instant,
    is_quiet,
    next_local,
)
from custom_components.vestahome.errors import DeliveryUncertain, OperationBusy
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_service import LibraryService
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore, encode
from custom_components.vestahome.schedule_wire import dispatch, parse
from tests.test_board_settings import draft
from tests.test_gateway_guarded_ledger import PollingWorkerLoop

NOW = datetime(2026, 10, 19, 12, tzinfo=UTC)


def original_reference(payload):
    return {
        "op": "original",
        "request": {
            "op": payload["op"],
            "store_id": payload["store_id"],
            "request_id": payload["request_id"],
            "fingerprint": hashlib.sha256(encode(payload).encode()).hexdigest(),
        },
    }


def board():
    return json.loads(LogicalMessage.blank().to_json())


def request(state, op="create", **fields):
    return {
        "op": op,
        "store_id": state["store_id"],
        "generation": str(state["generation"]),
        "request_id": str(uuid4()),
        **fields,
    }


def definition(local="2026-10-19T12:01", repeat="once", target="synthetic"):
    return {
        "target_id": target,
        "local": local,
        "repeat": repeat,
        "message": board(),
        "options": {},
    }


def synthetic_clock():
    # A deliberately fictional two-transition zone, independent of host timezone data.
    spring = int(datetime(2026, 3, 29, 1, tzinfo=UTC).timestamp())
    autumn = int(datetime(2026, 10, 25, 1, tzinfo=UTC).timestamp())
    data = b"TZif\0" + b"\0" * 15 + struct.pack(">6l", 0, 0, 0, 2, 2, 8)
    data += struct.pack(">2l", spring, autumn) + bytes((1, 0))
    data += struct.pack(">lbb", 0, 0, 0) + struct.pack(">lbb", 3600, 1, 4) + b"STD\0DST\0"
    return ZoneInfo.from_file(io.BytesIO(data), key="Synthetic/Clock")


class ClockTests(unittest.TestCase):
    def test_roundtrip_rejects_gap_and_chooses_first_fold_with_inert_synthetic_tzif(self):
        with patch(
            "custom_components.vestahome.domain.scheduling.zone", return_value=synthetic_clock()
        ):
            self.assertIsNone(instant("2026-03-29T01:30", "Synthetic/Clock"))
            self.assertEqual(
                instant("2026-10-25T01:30", "Synthetic/Clock"),
                datetime(2026, 10, 25, 0, 30, tzinfo=UTC),
            )
            item = {"repeat": "daily", "local": "2026-03-28T01:30", "zone": "Synthetic/Clock"}
            self.assertEqual(
                next_local(item, datetime(2026, 3, 28, 2, tzinfo=UTC)), "2026-03-29T01:30"
            )

    def test_quiet_hours_midnight_start_end_and_playground_policy_inputs(self):
        policy = default_quiet()
        self.assertFalse(is_quiet(policy, NOW, "UTC"))
        policy["enabled"] = True
        for when, expected in [
            ("2026-10-19T20:29:00+00:00", False),
            ("2026-10-19T20:30:00+00:00", True),
            ("2026-10-20T06:59:00+00:00", True),
            ("2026-10-20T07:00:00+00:00", False),
        ]:
            self.assertEqual(is_quiet(policy, datetime.fromisoformat(when), "UTC"), expected)


class ScheduleStoreTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix="vestahome-schedules-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "publication.sqlite3"
        self.store = ScheduleStore(self.path)
        self.state = self.store.initialize()

    def create(self, **kwargs):
        payload = request(self.store.snapshot(), id=str(uuid4()), definition=definition(**kwargs))
        self.store.mutate(payload, NOW, "UTC")
        return payload

    def test_create_reopen_original_receipt_and_metadata_only_wire(self):
        payload = self.create()
        first = self.store.snapshot()
        self.assertEqual(ScheduleStore(self.path).snapshot(), first)
        self.assertEqual(self.store.mutate(payload, NOW, "UTC"), first)
        self.assertEqual(first["entries"][0]["message"], board())
        with patch.object(
            schedule_rows, "_decode_row", side_effect=AssertionError("list opened a frame")
        ):
            listed = json.loads(dispatch(self.store, '{"op":"list"}', "UTC"))
        self.assertNotIn("message", listed["entries"][0])
        self.assertNotIn("receipts", listed)
        altered = {**payload, "definition": definition(target="other")}
        with self.assertRaisesRegex(ScheduleError, "schedule_operation_reused"):
            self.store.mutate(altered, NOW, "UTC")

    def test_native_batch_requires_admin_commit_and_exact_members_then_recovers(self):
        self.create()
        self.create(target="second")
        state = self.store.snapshot()
        reviewed = [{k: row[k] for k in ("id", "revision")} for row in state["entries"]]
        change = request(state, "delete_selected", entries=reviewed, confirm=True)
        with self.assertRaisesRegex(ScheduleError, "blocked"):
            dispatch(self.store, encode(change), "UTC")
        with self.assertRaisesRegex(ScheduleError, "stale_schedules"):
            stale = [reviewed[0], reviewed[1] | {"revision": 110}]
            dispatch(
                self.store, encode(change | {"entries": stale}), "UTC", before_commit=lambda: None
            )

        def revoked():
            raise ScheduleError("unauthorized")

        with self.assertRaisesRegex(ScheduleError, "unauthorized"):
            dispatch(self.store, encode(change), "UTC", before_commit=revoked)
        self.assertEqual(ScheduleStore(self.path).snapshot(), state)
        with (
            patch.object(self.store, "_after_commit", side_effect=ScheduleError("lost_reply")),
            self.assertRaisesRegex(ScheduleError, "lost_reply"),
        ):
            dispatch(self.store, encode(change), "UTC", before_commit=lambda: None)
        reopened = ScheduleStore(self.path)
        receipt = json.loads(dispatch(reopened, encode(original_reference(change)), "UTC"))
        self.assertEqual(receipt["original_outcome"], "committed")
        self.assertEqual(receipt["operation_id"], change["request_id"])
        self.assertEqual(reopened.snapshot()["entries"], [])

    def test_native_quiet_settings_reopen_with_original_and_reject_stale_policy(self):
        policy = default_quiet()
        policy["enabled"] = True
        policy["periods"][6] = {"enabled": True, "start": "22:30", "end": "06:15"}
        change = request(self.state, "quiet", quiet=policy)
        with patch.object(self.store, "_after_commit", side_effect=ScheduleError("lost_reply")):
            with self.assertRaisesRegex(ScheduleError, "lost_reply"):
                dispatch(self.store, encode(change), "UTC")

        reopened = ScheduleStore(self.path)
        receipt = json.loads(dispatch(reopened, encode(original_reference(change)), "UTC"))
        self.assertEqual(receipt["original_outcome"], "committed")
        self.assertEqual(receipt["operation_id"], change["request_id"])
        stale = request(self.state, "quiet", quiet=default_quiet())
        with self.assertRaisesRegex(ScheduleError, "stale_schedules"):
            dispatch(reopened, encode(stale), "UTC")
        current = json.loads(dispatch(reopened, '{"op":"list"}', "UTC"))
        self.assertEqual(current["generation"], str(int(change["generation"]) + 1))
        self.assertEqual(current["quiet"], policy)
        self.assertEqual(len(reopened.snapshot()["receipts"]), 1)

    def test_visibility_admission_reads_only_active_matching_occurrences(self):
        target = self.create(repeat="daily")
        inactive = self.create(target="paused")
        self.create(target="other")
        self.store.pause_targets({"paused"})
        candidate = self.store.read_active_targets({"synthetic", "paused"})
        self.assertEqual([entry["id"] for entry in candidate["entries"]], [target["id"]])
        self.assertEqual(candidate["receipts"], [])
        with patch.object(schedule_rows, "_decode_row", side_effect=AssertionError("full read")):
            public = self.store.read_native_targets({"synthetic", "paused"}, status=True)
        self.assertEqual(
            {entry["id"]: entry["state"] for entry in public["entries"]},
            {target["id"]: "active", inactive["id"]: "paused"},
        )
        self.assertEqual(public["receipts"], [])
        self.assertEqual(
            next(row for row in self.store.snapshot()["entries"] if row["id"] == inactive["id"])[
                "state"
            ],
            "paused",
        )

    def test_native_virtual_note_schedule_partitions_skip_unrelated_and_inactive_content(self):
        rotation = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, NoteMessage.blank()) for _ in range(2))
        )
        fields = definition(target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
        selected = request(
            self.store.snapshot(),
            id=str(uuid4()),
            definition=fields | {"message": encode_content(rotation)},
        )
        self.store.mutate(selected, NOW, "UTC")
        self.create()
        physical = request(
            self.store.snapshot(),
            id=str(uuid4()),
            definition=definition(target="physical-note")
            | {"message": encode_content(NoteMessage.blank())},
        )
        self.store.mutate(physical, NOW, "UTC")
        board_id = str(uuid4())
        row = {
            "id": board_id,
            "target_id": VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            "local": "2026-10-19T13:00",
            "repeat": "once",
            "zone": "UTC",
            "state": "active",
            "message": encode_content(NoteMessage.blank()),
            "options": {},
        }
        self.store._run(
            lambda state: state.update(
                note_entries=[row, row | {"id": str(uuid4()), "state": "paused"}],
                note_receipts=[
                    {
                        "id": physical["request_id"],
                        "actor": actor * 64,
                        "outcome": "committed",
                        "committed_revision": revision,
                    }
                    for actor, revision in (("a", 1), ("b", 2))
                ],
            ),
            write=True,
        )
        with patch.object(schedule_rows, "_decode_row", wraps=schedule_rows._decode_row) as decode:
            scope = self.store.read_active_targets({VIRTUAL_NOTE_PLAYBACK_TARGET_ID})
        self.assertEqual([entry["id"] for entry in scope["entries"]], [selected["id"]])
        self.assertEqual(scope["note_entries"], [row])
        self.assertEqual(decode.call_count, 2)
        self.assertEqual(scope["receipts"], [])
        self.assertEqual(scope["note_receipts"], [])
        with patch.object(
            schedule_rows, "_decode_row", side_effect=AssertionError("list opened a frame")
        ):
            listed = json.loads(dispatch(self.store, '{"op":"list"}', "UTC"))
            status = self.store.read_native_targets({VIRTUAL_NOTE_PLAYBACK_TARGET_ID}, status=True)
        self.assertEqual([row["id"] for row in status["entries"]], [selected["id"]])
        self.assertEqual([row["state"] for row in status["note_entries"]], ["active", "paused"])
        self.assertTrue(
            all("message" not in item for item in status["entries"] + status["note_entries"])
        )
        self.assertEqual(status["receipts"], [])
        self.assertEqual(status["note_receipts"], [])
        self.assertEqual(
            {entry["id"]: entry["content_kind"] for entry in listed["entries"]}[selected["id"]],
            "rotation",
        )
        self.assertTrue(all("message" not in entry for entry in listed["entries"]))
        self.assertNotIn(board_id, [row["id"] for row in self.store.read_due(NOW)["entries"]])
        with closing(self.store._connect(readonly=True)) as connection:
            rows = connection.execute(
                "SELECT position,definition_id FROM schedule_occurrences WHERE id IN (?,?)",
                (board_id, physical["id"]),
            ).fetchall()
            self.assertEqual(len(rows), 2)
            self.assertNotEqual(rows[0][0], rows[1][0])
            self.assertEqual(rows[0][1], rows[1][1])
        ordinary = self.store.read_snapshot(original=physical["request_id"])
        self.assertEqual(ordinary["receipts"][0]["id"], physical["request_id"])
        self.assertEqual(ordinary["note_receipts"], [])
        with closing(self.store._connect(readonly=True)) as connection:
            originals = connection.execute(
                "SELECT target_id,actor FROM schedule_originals WHERE operation_id=? ORDER BY actor",
                (physical["request_id"],),
            ).fetchall()
        self.assertEqual(
            originals,
            [
                (None, None),
                (VIRTUAL_NOTE_PLAYBACK_TARGET_ID, "a" * 64),
                (VIRTUAL_NOTE_PLAYBACK_TARGET_ID, "b" * 64),
            ],
        )

    def test_note_rotation_claim_reuses_one_verified_read_for_board_reservations(self):
        rotation = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, NoteMessage.blank()) for _ in range(2))
        )
        local = "2026-10-19T12:01"
        create = request(
            self.store.snapshot(),
            id=str(uuid4()),
            definition=definition(local=local, target=VIRTUAL_NOTE_PLAYBACK_TARGET_ID)
            | {"message": encode_content(rotation)},
        )
        self.store.mutate(create, NOW, "UTC")
        unrelated = self.create()
        reservation = dict(
            id=str(uuid4()),
            target_id=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            local=local,
            repeat="once",
            zone="UTC",
            state="active",
            message=encode_content(NoteMessage.blank()),
            options={},
        )
        self.store._run(
            lambda state: state.update(note_entries=[reservation], note_receipts=[]),
            write=True,
        )
        before = self.store.snapshot()
        with (
            patch.object(
                self.store, "_read_checked_state", wraps=self.store._read_checked_state
            ) as ledgers,
            patch.object(schedule_rows, "_decode_row", wraps=schedule_rows._decode_row) as decode,
        ):
            self.assertIsNone(self.store.claim(create["id"], 1, review_only=True)[0])
            ledgers.assert_called_once()
            self.assertCountEqual(
                [call.args[0] for call in decode.call_args_list], ["entries", "note_entries"]
            )
            decode.reset_mock()
            self.assertIsNotNone(self.store.claim(unrelated["id"], 1, review_only=True)[0])
            decode.assert_called_once()
            self.assertEqual(decode.call_args.args[0], "entries")

        rollback = sqlite3.OperationalError("synthetic read-only rollback")
        rollback.sqlite_errorcode = sqlite3.SQLITE_READONLY_ROLLBACK
        original_read = self.store._read_checked_state
        recovered = []

        def read_after_rollback(connection, *, optional=False):
            recovered.append(connection.execute("PRAGMA query_only").fetchone())
            if len(recovered) == 1:
                raise rollback
            return original_read(connection, optional=optional)

        with patch.object(self.store, "_read_checked_state", side_effect=read_after_rollback):
            self.assertIsNone(self.store.claim(create["id"], 1, review_only=True)[0])
        self.assertEqual(recovered, [(0,), (0,)])
        self.assertEqual(ScheduleStore(self.path).snapshot(), before)

    def test_schedule_reads_existing_note_occurrence_and_original_without_rewriting(self):
        identity, operation, actor = str(uuid4()), str(uuid4()), "a" * 64
        metadata = dict(
            id=identity,
            state="active",
            local="2026-10-19T12:01",
            repeat="once",
            zone="UTC",
            target_id=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
        )
        row = (
            {"target_id": VIRTUAL_NOTE_PLAYBACK_TARGET_ID}
            | metadata
            | {
                "message": encode_content(NoteMessage.blank()),
                "options": {},
            }
        )
        receipt = dict(id=operation, actor=actor, outcome="committed", committed_revision=1)
        self.store._run(
            lambda value: value.update(note_entries=[row], note_receipts=[receipt]), write=True
        )

        with closing(self.store._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            ledger = self.store._read(connection)
            # Match the prior writer's bytes with the target key placed last, regardless
            # of the caller's field order in the current canonical representation.
            payload = encode(metadata)
            digest = hashlib.sha256(payload.encode("ascii")).hexdigest()
            connection.execute(
                "UPDATE schedule_occurrences SET payload=?,digest=? WHERE id=?",
                (payload, digest, identity),
            )
            self.store._write_state(
                connection, schedule_rows._manifest_state(connection, "main", ledger, encode)
            )
            connection.execute("COMMIT")

        reopened = ScheduleStore(self.path)
        self.assertEqual(reopened.snapshot()["note_entries"], [row])
        self.assertEqual(reopened.snapshot()["note_receipts"], [receipt])
        with closing(reopened._connect(readonly=True)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT payload,digest FROM schedule_occurrences WHERE id=?", (identity,)
                ).fetchone(),
                (payload, digest),
            )
            self.assertEqual(
                connection.execute(
                    "SELECT payload FROM schedule_originals WHERE id=?", (actor + ":" + operation,)
                ).fetchone(),
                (encode(receipt),),
            )

    def test_resume_wire_checks_visibility_after_reopen_and_preserves_original_receipt(self):
        created = self.create(repeat="daily")
        other = self.create(target="other")
        self.assertEqual(self.store.pause_targets({"synthetic"}), 1)
        self.store = ScheduleStore(self.path)
        snapshot = self.store.snapshot()
        rows = {row["id"]: row for row in snapshot["entries"]}
        self.assertEqual(rows[created["id"]]["state"], "paused")
        self.assertEqual(rows[other["id"]]["state"], "active")
        revision = rows[created["id"]]["revision"]
        with self.assertRaisesRegex(ScheduleError, "stale_schedules"):
            self.store.claim(created["id"], revision, manual=True)
        payload = json.dumps(request(snapshot, "resume", id=created["id"], revision=revision))
        after_due = NOW + timedelta(days=1, minutes=1)
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            dispatch(self.store, payload, "UTC", now=after_due, is_visible=lambda _: False)
        with (
            patch.object(self.store, "read_snapshot", side_effect=AssertionError("pre-read")),
            patch.object(
                schedule_rows, "write_reviewed_rows", wraps=schedule_rows.write_reviewed_rows
            ) as write,
        ):
            result = json.loads(
                dispatch(self.store, payload, "UTC", now=after_due, is_visible=lambda _: True)
            )
        write.assert_called_once()
        changed = write.call_args.args[2]
        self.assertEqual([entry["id"] for entry in changed["entries"]], [created["id"]])
        self.assertEqual(
            [receipt["id"] for receipt in changed["receipts"]], [json.loads(payload)["request_id"]]
        )
        self.assertEqual(result["entries"][0]["local"], "2026-10-21T12:01")
        self.assertEqual(result["entries"][0]["state"], "active")
        row = next(row for row in self.store.snapshot()["entries"] if row["id"] == created["id"])
        self.assertEqual((row["state"], row["local"]), ("active", "2026-10-21T12:01"))
        self.assertEqual(result["entries"][1]["id"], other["id"])
        self.assertEqual(result["operation_id"], json.loads(payload)["request_id"])
        original = json.loads(
            dispatch(self.store, payload, "UTC", now=after_due, is_visible=lambda _: False)
        )
        self.assertEqual(original, result)
        recovered = json.loads(
            dispatch(
                ScheduleStore(self.path),
                json.dumps(original_reference(json.loads(payload))),
                "UTC",
            )
        )
        self.assertEqual(recovered["original_outcome"], "committed")
        self.assertEqual(recovered["store_id"], result["store_id"])
        self.assertEqual(recovered["generation"], result["generation"])
        self.assertNotIn("entries", recovered)

    def test_invalid_conflicting_stale_and_duplicate_identity_changes_are_atomic(self):
        first = self.create()
        snapshot = self.store.snapshot()
        for payload, code in [
            (request(snapshot, id=str(uuid4()), definition=definition()), "schedule_conflict"),
            (
                request(snapshot, id=first["id"], definition=definition(local="2026-10-19T12:02")),
                "schedule_identity_reused",
            ),
            (
                request(snapshot, id=str(uuid4()), definition=definition(local="2026-10-19T11:00")),
                "schedule_future_required",
            ),
            (
                {
                    **request(
                        snapshot, id=str(uuid4()), definition=definition(local="2026-10-19T12:03")
                    ),
                    "generation": "0",
                },
                "stale_schedules",
            ),
        ]:
            with self.subTest(code=code), self.assertRaisesRegex(ScheduleError, code):
                self.store.mutate(payload, NOW, "UTC")
            self.assertEqual(self.store.snapshot(), snapshot)

    def test_edit_delete_and_claim_fences_preserve_captured_message(self):
        payload = self.create()
        state = self.store.snapshot()
        self.store.mutate(
            request(
                state,
                "edit",
                id=payload["id"],
                definition=definition(local="2026-10-19T13:00", repeat="weekly"),
            ),
            NOW,
            "UTC",
        )
        entry = self.store.snapshot()["entries"][0]
        captured, _ = self.store.claim(entry["id"], entry["revision"])
        state = self.store.snapshot()
        with self.assertRaisesRegex(ScheduleError, "schedule_running"):
            self.store.mutate(request(state, "delete", id=entry["id"], confirm=True), NOW, "UTC")
        self.store.finish(captured, "published", NOW + timedelta(hours=1))
        state = self.store.snapshot()
        self.assertEqual(len(state["entries"]), 1)
        self.assertEqual(state["entries"][0]["local"], "2026-10-26T13:00")
        self.assertEqual(state["entries"][0]["message"], board())
        self.store.mutate(
            request(state, "delete", id=state["entries"][0]["id"], confirm=True), NOW, "UTC"
        )
        self.assertEqual(self.store.snapshot()["entries"], [])

    def test_failed_commit_rolls_back_and_lost_reply_replays_only_original(self):
        payload = request(self.state, id=str(uuid4()), definition=definition())
        with patch.object(self.store, "_before_commit", side_effect=ScheduleError("synthetic")):
            with self.assertRaisesRegex(ScheduleError, "synthetic"):
                self.store.mutate(payload, NOW, "UTC")
        self.assertEqual(self.store.snapshot()["entries"], [])
        with patch.object(self.store, "_after_commit", side_effect=ScheduleError("synthetic")):
            with self.assertRaises(ScheduleError):
                self.store.mutate(payload, NOW, "UTC")
        reopened = ScheduleStore(self.path)
        self.assertEqual(len(reopened.mutate(payload, NOW, "UTC")["entries"]), 1)
        manual = request(
            reopened.snapshot(),
            "publish_now",
            id=payload["id"],
            revision=1,
            override_quiet=False,
            confirm=True,
        )
        captured, _ = reopened.claim(payload["id"], 1, manual=True, request=manual)
        pending = reopened.snapshot()

        def interrupt_receipt(connection, _schema, kind, key, *_):
            self.assertEqual((kind, key), ("receipts", manual["request_id"]))
            self.assertIsNone(
                connection.execute(
                    "SELECT id FROM schedule_occurrences WHERE id=?", (payload["id"],)
                ).fetchone()
            )
            raise ScheduleError("synthetic")

        with (
            patch.object(schedule_rows, "_write_row", side_effect=interrupt_receipt) as fault,
            self.assertRaisesRegex(ScheduleError, "synthetic"),
        ):
            reopened.finish(captured, "published", NOW)
        fault.assert_called_once()
        self.assertEqual(ScheduleStore(self.path).snapshot(), pending)
        self.assertEqual(pending["receipts"][-1]["outcome"], "pending")
        self.assertEqual(pending["entries"][0]["state"], "claimed")

    def test_missing_registered_file_corruption_and_replacement_never_reset(self):
        self.path.unlink()
        fresh = ScheduleStore(self.path)
        for call in (fresh.snapshot, fresh.initialize):
            with self.assertRaises(ScheduleError):
                call()
        self.assertFalse(self.path.exists())

    def test_corrupt_digest_is_rejected_unchanged(self):
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("UPDATE schedule_state SET digest=?", ("0" * 64,))
        before = self.path.read_bytes()
        with self.assertRaises(ScheduleError):
            ScheduleStore(self.path).snapshot()
        self.assertEqual(before, self.path.read_bytes())

    def test_strict_wire_rejects_duplicate_members_before_storage(self):
        for payload in [
            '{"op":"list","op":"initialize"}',
            '{"op":"initialize","confirm":1}',
            '{"op":"delete"}',
            '{"op":"publish_now"}',
            "[]",
        ]:
            with self.assertRaisesRegex(ScheduleError, "invalid_schedule_request"):
                parse(payload)

    def test_crash_before_after_create_claim_and_completion_never_replays_an_occurrence(self):
        script = Path(__file__).resolve().parents[1] / "tools/schedule_crash_child.py"
        for kind in ("create", "claim", "finish"):
            for moment in ("before", "after"):
                with (
                    self.subTest(kind=kind, moment=moment),
                    TemporaryDirectory(prefix="vestahome-schedule-crash-") as root,
                ):
                    path = Path(root) / "publication.sqlite3"
                    store = ScheduleStore(path)
                    state = store.initialize()
                    payload = request(state, id=str(uuid4()), definition=definition())
                    if kind != "create":
                        store.mutate(payload, NOW, "UTC")
                    if kind == "finish":
                        entry = store.snapshot()["entries"][0]
                        store.claim(entry["id"], entry["revision"])
                    child = subprocess.run(
                        [
                            sys.executable,
                            "-B",
                            "-W",
                            "error",
                            str(script),
                            str(path),
                            kind + "-" + moment,
                            json.dumps(payload),
                        ],
                        capture_output=True,
                        timeout=15,
                        check=False,
                    )
                    self.assertEqual(child.returncode, 73, child.stderr.decode())
                    reopened = ScheduleStore(path)
                    state = reopened.snapshot()
                    if kind == "create":
                        self.assertEqual(len(state["entries"]), int(moment == "after"))
                        self.assertEqual(len(reopened.mutate(payload, NOW, "UTC")["entries"]), 1)
                    elif kind == "claim":
                        self.assertEqual(
                            state["entries"][0]["state"],
                            "claimed" if moment == "after" else "active",
                        )
                    else:
                        self.assertEqual(len(state["entries"]), int(moment == "before"))

    def test_recurring_offline_catchup_keeps_stable_series_and_only_latest_hundred_misses(self):
        payload = self.create(repeat="daily")
        entry = self.store.snapshot()["entries"][0]
        captured, _ = self.store.claim(entry["id"], entry["revision"])
        self.store.finish(captured, "startup_overdue", NOW + timedelta(days=500))
        state = self.store.snapshot()
        active = [item for item in state["entries"] if item["state"] == "active"]
        missed = [item for item in state["entries"] if item["state"] == "missed"]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["id"], payload["id"])
        self.assertEqual(len(missed), 100)
        self.assertTrue(
            all(
                item["series_id"] == payload["id"] and item["id"] != payload["id"]
                for item in missed
            )
        )

    def test_only_independent_misses_can_be_rescheduled(self):
        for repeat in ("once", "daily"):
            created = self.create(repeat=repeat)
            captured, _ = self.store.claim(created["id"], 1)
            self.store.finish(captured, "startup_overdue", NOW + timedelta(minutes=2))
            state = self.store.snapshot()
            row = next(entry for entry in state["entries"] if entry["state"] == "missed")
            edit = request(state, "edit", id=row["id"], definition=definition("2026-10-19T13:00"))
            if repeat == "daily":
                with self.assertRaisesRegex(ScheduleError, "invalid_schedule_edit"):
                    self.store.mutate(edit, NOW, "UTC")
                self.assertEqual(ScheduleStore(self.path).snapshot(), state)
            else:
                self.store.mutate(edit, NOW, "UTC")
                updated = ScheduleStore(self.path).snapshot()["entries"][0]
                self.assertEqual(
                    (updated["id"], updated["state"], updated["reason"]), (row["id"], "active", "")
                )

    def test_completed_series_retains_only_the_later_elapsed_clocks(self):
        payload = self.create(repeat="daily")
        entry = self.store.snapshot()["entries"][0]
        captured, _ = self.store.claim(entry["id"], entry["revision"])
        intended = datetime.fromisoformat(entry["local"]).replace(tzinfo=UTC)
        self.store.finish(captured, "published", intended + timedelta(days=2, minutes=1))
        rows = self.store.snapshot()["entries"]
        missed = [row for row in rows if row["state"] == "missed"]
        self.assertEqual(
            [row["local"] for row in missed],
            [
                (intended + timedelta(days=offset))
                .replace(tzinfo=None)
                .isoformat(timespec="minutes")
                for offset in (1, 2)
            ],
        )
        self.assertTrue(
            all(row["series_id"] == payload["id"] and row["reason"] == "late" for row in missed)
        )
        self.assertEqual(next(row for row in rows if row["state"] == "active")["id"], payload["id"])

    def test_schedule_edit_cannot_change_captured_board_or_transition(self):
        payload = self.create()
        state = self.store.snapshot()
        changed = definition(local="2026-10-19T13:00")
        changed["message"]["bits"][0][0] = "A"
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_edit"):
            self.store.mutate(
                request(state, "edit", id=payload["id"], definition=changed), NOW, "UTC"
            )
        self.assertEqual(self.store.snapshot(), state)


class ScheduleRuntimeTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = PollingWorkerLoop

    async def test_direct_physical_note_uses_native_schedule_and_read_only_original_lookup(self):
        self.target.product = "Note"
        frame = NoteMessage.blank()
        body = definition() | {"message": encode_content(frame), "options": {"strategy": "column"}}
        state = await self.worker(self.store.snapshot)
        payload = request(state, id=str(uuid4()), definition=body)
        await self.worker(lambda: dispatch(self.store, json.dumps(payload), "UTC", now=NOW))
        original = original_reference(payload)
        with patch(
            "custom_components.vestahome.schedule_rows._decode_row",
            wraps=schedule_rows._decode_row,
        ) as decoded:
            raw = await self.worker(lambda: dispatch(self.store, json.dumps(original), "UTC"))
        self.assertEqual([call.args[0] for call in decoded.call_args_list], ["receipts"])
        receipt = json.loads(raw)
        self.assertEqual(receipt["original_outcome"], "committed")
        self.assertNotIn("entries", receipt)
        self.assertEqual(self.sends, [])
        self.now += timedelta(minutes=1)
        await self.runtime.tick()
        await self.runtime.tick()
        self.assertEqual(self.sends, [(frame, {"strategy": "column"})])
        mismatch = original_reference(payload | {"id": str(uuid4())})
        with self.assertRaisesRegex(ScheduleError, "schedule_operation_reused"):
            await self.worker(lambda: dispatch(self.store, json.dumps(mismatch), "UTC"))
        missing = original_reference(payload | {"request_id": str(uuid4())})
        receipt = await self.worker(lambda: dispatch(self.store, json.dumps(missing), "UTC"))
        self.assertIsNone(json.loads(receipt)["original_outcome"])
        self.assertEqual(len(self.sends), 1)

    async def test_shared_required_without_executor_refuses_due_and_manual_for_each_product(self):
        owner = self.runtime.owner = SimpleNamespace(connected_required=True)
        for product in ("Note", "Flagship"):
            self.target.product = product
            state = await self.worker(self.store.snapshot)
            body = definition()
            if product == "Note":
                body["message"] = encode_content(NoteMessage.blank())
            payload = request(state, id=str(uuid4()), definition=body)
            await self.worker(lambda payload=payload: self.store.mutate(payload, NOW, "UTC"))
            self.now = NOW + timedelta(minutes=1)
            await self.runtime.tick()
            reopened = ScheduleStore(self.store.path)
            await self.worker(reopened.initialize)
            state = await self.worker(reopened.snapshot)
            entry = next(row for row in state["entries"] if row["id"] == payload["id"])
            self.assertEqual((entry["state"], entry["reason"]), ("missed", "target_unavailable"))
            run = request(
                state,
                "publish_now",
                id=entry["id"],
                revision=entry["revision"],
                override_quiet=False,
                confirm=True,
            )
            for required in (True, False):
                owner.connected_required = required
                outcome = json.loads(await self.runtime.manual(json.dumps(run)))
                self.assertEqual(outcome["publication_outcome"], "target_unavailable")
            owner.connected_required = True
            self.assertEqual(self.sends, [])

    async def test_direct_schedule_rejects_wrong_frame_even_when_execution_is_allowed(self):
        for product, frame in (
            ("Flagship", encode_content(NoteMessage.blank())),
            ("Note", definition()["message"]),
        ):
            self.target.product = product
            state = await self.worker(self.store.snapshot)
            payload = request(state, id=str(uuid4()), definition=definition() | {"message": frame})
            await self.worker(lambda payload=payload: self.store.mutate(payload, NOW, "UTC"))
            self.now = NOW + timedelta(minutes=1)
            await self.runtime.tick()
            self.assertEqual(self.sends, [])

    async def test_restart_publication_carries_saved_creator_and_resets_context(self):
        from custom_components.vestahome.attribution_store import (
            PUBLICATION_ACTOR,
            AttributionStore,
        )

        audit = AttributionStore(self.store.path.parent / "attribution.sqlite3")
        self.service.attribution_store = audit
        captured = {}
        targets = {}
        expected = {}

        def target_for(identity, product):
            async def publish(message, *, admission, **_options):
                admission()
                self.assertNotIn(identity, captured)
                captured[identity] = (message, PUBLICATION_ACTOR.get())

            return SimpleNamespace(
                closed=False, virtual=False, product=product, async_publish=publish
            )

        with patch("custom_components.vestahome.schedule_wire.datetime", wraps=datetime) as clock:
            clock.now.return_value = NOW
            for identity, product, frame, actor in (
                ("native-flagship", "Flagship", LogicalMessage.blank(), "flagship-creator"),
                ("native-note", "Note", NoteMessage.blank(), "note-creator"),
                ("native-unattributed", "Note", NoteMessage.blank(), None),
            ):
                state = await self.worker(self.store.snapshot)
                payload = request(
                    state,
                    id=str(uuid4()),
                    definition=definition(target=identity) | {"message": encode_content(frame)},
                )
                await self.service.async_schedule_request(json.dumps(payload), "UTC", actor=actor)
                targets[identity] = target_for(identity, product)
                expected[identity] = (frame, actor)
        self.service.attribution_store = AttributionStore(audit.path)
        self.service._schedules = ScheduleStore(self.store.path)
        self.runtime.resolve = targets.get
        self.now = NOW + timedelta(minutes=1)
        await self.runtime.tick()
        await self.runtime.tick()
        self.assertEqual(captured, expected)
        self.assertEqual((await self.worker(self.runtime.store.snapshot))["entries"], [])
        self.assertIsNone(PUBLICATION_ACTOR.get())

    async def asyncSetUp(self):
        directory = TemporaryDirectory(prefix="vestahome-schedule-runtime-")
        self.addCleanup(directory.cleanup)
        # Library startup must exclusively create the shared storage directory.
        root = Path(directory.name) / "content"
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        self.library = InstallationRepository(root / "library.sqlite3")
        self.store = ScheduleStore(root / "publication.sqlite3")
        self.service = LibraryService(self.library, self.worker, schedules=self.store)
        self.addAsyncCleanup(self.service.async_close)
        await self.service.async_start()
        await self.worker(self.store.initialize)
        self.now = NOW
        self.sends = []
        self.failure = None

        async def publish(message, *, admission=None, **options):
            if self.failure is not None:
                raise self.failure
            if admission:
                admission()
            self.sends.append((message, options))

        self.target = SimpleNamespace(closed=False, virtual=False, async_publish=publish)
        self.runtime = ScheduleRuntime(
            self.service, lambda _: self.target, lambda: "UTC", clock=lambda: self.now
        )
        self.addAsyncCleanup(self.runtime.close)

    async def worker(self, call):
        future = self.pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def create(self, **kwargs):
        state = await self.worker(self.store.snapshot)
        payload = request(state, id=str(uuid4()), definition=definition(**kwargs))
        await self.worker(lambda: self.store.mutate(payload, NOW, "UTC"))
        return payload

    async def test_held_note_frame_review_cannot_stall_an_independent_due_board(self):
        from contextlib import asynccontextmanager

        release, reviewing, published = asyncio.Event(), asyncio.Event(), asyncio.Event()

        @asynccontextmanager
        async def review(*_args, **_kwargs):
            reviewing.set()
            await release.wait()
            yield None

        async def publish(_message, *, admission, **_options):
            admission()
            published.set()

        self.runtime.owner = SimpleNamespace(
            note_playground=SimpleNamespace(review_scheduled_frame=review),
            connected_library=None,
        )
        self.target.async_publish = publish
        await self.create(target="physical")
        await self.create(target="another", local="2026-10-19T12:02")
        self.now += timedelta(minutes=1)
        task = asyncio.create_task(self.runtime.tick())
        try:
            await asyncio.wait_for(reviewing.wait(), 5)
            await asyncio.wait_for(published.wait(), 5)
            published.clear()
            self.now += timedelta(minutes=1)
            await asyncio.wait_for(self.runtime.tick(), 5)
            self.assertTrue(published.is_set())
            self.assertFalse(task.done())
        finally:
            release.set()
            await task
        self.assertEqual((await self.worker(self.store.snapshot))["entries"], [])

    async def test_real_clock_observes_next_minute_during_an_earlier_delivery(self):
        entered, release, other = asyncio.Event(), asyncio.Event(), asyncio.Event()
        sent = []

        def target(name):
            async def publish(_message, *, admission, **_options):
                admission()
                sent.append(name)
                if name == "first":
                    entered.set()
                    await release.wait()
                else:
                    other.set()

            return SimpleNamespace(closed=False, virtual=False, async_publish=publish)

        self.runtime.resolve = {name: target(name) for name in ("first", "second")}.get
        await self.create(target="first")
        await self.create(target="second", local="2026-10-19T12:02")
        self.now += timedelta(minutes=1)
        self.runtime.start()
        try:
            await asyncio.wait_for(entered.wait(), 5)
            self.now += timedelta(minutes=1)
            self.runtime.wake.set()
            await asyncio.wait_for(other.wait(), 5)
            await self.runtime.tick()
            self.assertEqual(sent, ["first", "second"])
            self.assertFalse(self.runtime.idle.is_set())
            self.now += timedelta(minutes=1, seconds=2)
        finally:
            release.set()
            await asyncio.wait_for(self.runtime.idle.wait(), 5)
        self.service._schedules = ScheduleStore(self.store.path)
        await self.runtime.tick()
        self.assertEqual(sent, ["first", "second"])
        self.assertEqual((await self.worker(self.runtime.store.snapshot))["entries"], [])

    async def test_held_manual_schedule_reserves_only_its_own_target(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def hold(_message, *, admission, **_options):
            admission()
            entered.set()
            await release.wait()

        first = SimpleNamespace(closed=False, virtual=False, async_publish=hold)
        self.runtime.resolve = {"first": first, "second": self.target}.get
        created = await self.create(target="first")
        await self.create(target="second")
        state = await self.worker(self.store.snapshot)
        row = next(row for row in state["entries"] if row["id"] == created["id"])
        payload = json.dumps(
            request(
                state,
                "publish_now",
                id=row["id"],
                revision=row["revision"],
                override_quiet=False,
                confirm=True,
            )
        )
        task = asyncio.create_task(self.runtime.manual(payload))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            self.now += timedelta(minutes=1)
            await self.runtime.tick()
            self.assertEqual(len(self.sends), 1)
            (pending,) = (await self.worker(self.store.snapshot))["entries"]
            self.assertEqual((pending["target_id"], pending["state"]), ("first", "claimed"))
        finally:
            release.set()
            response = json.loads(await task)
        self.assertEqual(response["publication_outcome"], "published")
        self.assertEqual(
            (await self.worker(ScheduleStore(self.store.path).snapshot))["entries"], []
        )

    async def test_held_target_does_not_delay_eight_same_minute_peers_or_replay(self):
        release, others = asyncio.Event(), asyncio.Event()
        delivered, targets = [], {}

        def board_for(identity):
            async def publish(_message, *, admission, **_options):
                admission()
                if identity == "board-0":
                    await release.wait()
                delivered.append(identity)
                if len(delivered) == 8:
                    others.set()

            return SimpleNamespace(closed=False, virtual=False, async_publish=publish)

        for index in range(9):
            identity = f"board-{index}"
            targets[identity] = board_for(identity)
            await self.create(target=identity)
        self.runtime.resolve = targets.get
        self.now += timedelta(minutes=1)
        task = asyncio.create_task(self.runtime.tick())
        try:
            await asyncio.wait_for(others.wait(), 5)
            self.assertCountEqual(delivered, list(targets)[1:])
            self.assertFalse(task.done())
        finally:
            release.set()
            await task
        self.service._schedules = ScheduleStore(self.store.path)
        await self.runtime.tick()
        self.assertCountEqual(delivered, targets)
        self.assertEqual((await self.worker(self.runtime.store.snapshot))["entries"], [])

    async def test_cancelled_board_claim_drains_without_delivery_or_recovery_send(self):
        for frame in (LogicalMessage.blank(), NoteMessage.blank()):
            product = "Note" if type(frame) is NoteMessage else "Flagship"
            self.target.product = product
            state = await self.worker(self.store.snapshot)
            payload = request(
                state,
                id=str(uuid4()),
                definition=definition(target=product) | {"message": encode_content(frame)},
            )
            await self.worker(lambda payload=payload: self.store.mutate(payload, NOW, "UTC"))
            self.now = NOW + timedelta(minutes=1)
            entered, release = asyncio.Event(), asyncio.Event()
            call = self.runtime.call

            async def delay_claim(
                method, *args, call=call, entered=entered, release=release, **kwargs
            ):
                result = await call(method, *args, **kwargs)
                if method == self.store.claim:
                    entered.set()
                    await release.wait()
                return result

            with patch.object(self.runtime, "call", delay_claim):
                task = asyncio.create_task(self.runtime.tick())
                try:
                    await asyncio.wait_for(entered.wait(), 5)
                    task.cancel()
                    await asyncio.sleep(0)
                    self.assertFalse(task.done())
                finally:
                    release.set()
                    with self.assertRaises(asyncio.CancelledError):
                        await asyncio.wait_for(task, 5)
            self.store = self.service._schedules = ScheduleStore(self.store.path)
            row = (await self.worker(self.store.snapshot))["entries"][-1]
            self.assertEqual((row["state"], row["reason"]), ("missed", "target_unavailable"))
            await self.runtime.tick()
            self.assertEqual(self.sends, [])

    async def test_due_once_publishes_exactly_once_and_remains_complete_after_restart(self):
        await self.create()
        await self.runtime.tick()
        self.now += timedelta(minutes=1)
        await self.runtime.tick()
        await self.runtime.tick()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual((await self.worker(self.store.snapshot))["entries"], [])

    async def test_retired_due_window_and_worker_claim_leave_the_occurrence_active(self):
        await self.create()
        self.now += timedelta(minutes=1)
        original = await self.worker(self.store.snapshot)
        read_due = self.store.read_due

        def retire_during_read(observed):
            value = read_due(observed)
            self.runtime.invalidate()
            return value

        with patch.object(self.store, "read_due", side_effect=retire_during_read):
            self.assertIsNone(await self.runtime.tick())
        self.assertEqual(await self.worker(self.store.snapshot), original)

        with patch.object(
            self.store, "_before_commit", side_effect=lambda _: self.runtime.invalidate()
        ):
            self.assertIsNone(await self.runtime.tick())
        self.assertEqual(await self.worker(self.store.snapshot), original)
        self.assertEqual(self.sends, [])

        await self.runtime.tick()
        await self.runtime.tick()
        self.assertEqual(len(self.sends), 1)
        self.assertEqual((await self.worker(self.store.snapshot))["entries"], [])

    async def test_due_exactly_at_cutoff_delivers_both_physical_products_once(self):
        targets = {}
        expected = {}
        for frame in (LogicalMessage.blank(), NoteMessage.blank()):
            product = "Note" if type(frame) is NoteMessage else "Flagship"
            for offset, timing in ((-1, "before"), (0, "at"), (1, "after")):
                identity = f"{product}-{timing}"
                due = NOW + timedelta(minutes=2 + offset)
                state = await self.worker(self.store.snapshot)
                payload = request(
                    state,
                    id=str(uuid4()),
                    definition=definition(target=identity, local=due.strftime("%Y-%m-%dT%H:%M"))
                    | {"message": encode_content(frame)},
                )
                await self.worker(lambda payload=payload: self.store.mutate(payload, NOW, "UTC"))

                async def publish(message, *, admission, sent=identity):
                    admission()
                    self.sends.append((sent, message))

                targets[identity] = SimpleNamespace(
                    closed=False, virtual=False, product=product, async_publish=publish
                )
                if offset >= 0:
                    expected[identity] = frame

        self.now = NOW + timedelta(minutes=2)
        reopened = ScheduleRuntime(self.service, targets.get, lambda: "UTC", clock=lambda: self.now)
        self.addAsyncCleanup(reopened.close)
        await reopened.tick()
        await reopened.tick()
        self.assertCountEqual(
            self.sends, [(key, frame) for key, frame in expected.items() if key.endswith("-at")]
        )
        self.now += timedelta(minutes=1)
        await reopened.tick()
        await reopened.tick()
        self.assertCountEqual(self.sends, list(expected.items()))
        remaining = (await self.worker(self.store.snapshot))["entries"]
        self.assertCountEqual(
            [(row["target_id"], row["reason"]) for row in remaining],
            [("Flagship-before", "startup_overdue"), ("Note-before", "startup_overdue")],
        )

    async def test_physical_products_keep_the_same_due_outcome_after_a_lost_device_reply(self):
        targets = {}
        expected = {}
        for frame in (LogicalMessage.blank(), NoteMessage.blank()):
            product = "Note" if type(frame) is NoteMessage else "Flagship"
            for lost_reply in (False, True):
                identity = f"{product}-{lost_reply}"

                async def publish(message, *, admission, sent=identity, lost=lost_reply):
                    admission()
                    self.sends.append((sent, message))
                    if lost:
                        raise DeliveryUncertain()

                targets[identity] = SimpleNamespace(
                    closed=False, virtual=False, product=product, async_publish=publish
                )
                expected[identity] = frame
                state = await self.worker(self.store.snapshot)
                payload = request(
                    state,
                    id=str(uuid4()),
                    definition=definition(target=identity) | {"message": encode_content(frame)},
                )
                await self.worker(lambda payload=payload: self.store.mutate(payload, NOW, "UTC"))

        self.runtime.resolve = targets.get
        await self.runtime.tick()
        self.now += timedelta(minutes=1)
        await self.runtime.tick()
        await self.runtime.tick()
        self.assertEqual(len(self.sends), len(expected))
        self.assertEqual(dict(self.sends), expected)
        stored = ScheduleStore(self.store.path)
        remaining = (await self.worker(stored.snapshot))["entries"]
        self.assertEqual(
            {row["target_id"]: row["state"] for row in remaining},
            {"Flagship-True": "uncertain", "Note-True": "uncertain"},
        )

    async def test_visibility_pause_does_not_replay_after_show(self):
        hidden = await self.create(repeat="daily")
        await self.create(target="other")
        self.runtime.target_visible = lambda target: target != "synthetic"
        await self.runtime.pause_for_visibility({"synthetic"})
        self.now += timedelta(minutes=1)
        await self.runtime.tick()
        self.assertEqual(len(self.sends), 1)
        self.runtime.target_visible = lambda _target: True
        await self.runtime.tick()
        self.assertEqual(len(self.sends), 1)
        row = (await self.worker(self.store.snapshot))["entries"][0]
        self.assertEqual((row["id"], row["state"]), (hidden["id"], "paused"))

    async def test_hide_settles_before_first_schedule_is_created(self):
        for existing_publication in (False, True):
            with self.subTest(existing_publication=existing_publication):
                directory = self.store.path.parent / str(existing_publication)
                directory.mkdir()
                schedules = ScheduleStore(directory / "publication.sqlite3")
                self.service._schedules = schedules
                if existing_publication:
                    await self.worker(schedules.history.prepare_capture)
                store = BoardSettingsStore(directory)
                before = BoardSettings().edit(
                    draft(preferred="synthetic", keys=("synthetic",)), {"synthetic"}
                )
                await self.worker(partial(store.save, BoardSettings(), before))
                after = before.edit(
                    draft(before, preferred="synthetic", keys=("synthetic",)),
                    {"synthetic"},
                    hidden_entry_ids=["synthetic"],
                )
                native = (NativeBoardSettings("synthetic", "Example", True, None, None, False),)
                intent = BoardSaveIntent(before, after, native, native)
                await self.worker(partial(store.replace_intent, None, intent))

                def revoke():
                    raise BoardSettingsError("unauthorized")

                if existing_publication:
                    with self.assertRaisesRegex(LibraryError, "unauthorized"):
                        await self.runtime.pause_for_visibility(
                            {"synthetic"}, board_settings=(store, intent), admit=revoke
                        )
                    self.assertEqual(await self.worker(store.load), before)
                await self.runtime.pause_for_visibility(
                    {"synthetic"}, board_settings=(store, intent)
                )
                self.assertEqual(await self.worker(store.load), after)
                self.assertIsNone(after.preferred)
                self.assertEqual(await self.worker(schedules.snapshot), {"state": "uninitialized"})
                self.assertEqual(self.sends, [])

    async def test_hide_commits_settings_and_schedule_together_and_recovers_original(self):
        published = await self.create(repeat="daily")
        unrelated = await self.create(target="other")
        store = BoardSettingsStore(self.store.path.parent)
        before = BoardSettings().edit(
            draft(preferred="synthetic", keys=("synthetic",)), {"synthetic"}
        )
        await self.worker(lambda: store.save(BoardSettings(), before))
        after = before.edit(
            draft(before, preferred="synthetic", keys=("synthetic",)),
            {"synthetic"},
            hidden_entry_ids=["synthetic"],
        )
        native = (NativeBoardSettings("synthetic", "Example", False, None, None, True),)
        intent = BoardSaveIntent(before, after, native, native)
        await self.worker(lambda: store.replace_intent(None, intent))

        authority_checks = []

        def revoke():
            authority_checks.append(asyncio.get_running_loop())
            raise BoardSettingsError("unauthorized")

        async def settle(settings, admit=None, *, reviewed=intent):
            await self.runtime.pause_for_visibility(
                {"synthetic"}, board_settings=(settings, reviewed), admit=admit
            )

        async def reopened():
            current = await self.worker(BoardSettingsStore(store.directory).load)
            rows = (await self.worker(ScheduleStore(self.store.path).snapshot))["entries"]
            return current, {row["id"]: row["state"] for row in rows}

        self.assertEqual(store.path, self.store.path)

        def reject_after_staging(connection):
            self.assertEqual(
                [row[1] for row in connection.execute("PRAGMA database_list")], ["main"]
            )
            self.assertEqual(store._read(connection), after)
            raise OSError("interrupted after staging")

        with (
            patch.object(self.store, "_before_commit", side_effect=reject_after_staging),
            self.assertRaises(LibraryError),
        ):
            await settle(store)
        self.assertEqual(
            await reopened(), (before, {published["id"]: "active", unrelated["id"]: "active"})
        )
        with self.assertRaisesRegex(LibraryError, "unauthorized"):
            await settle(store, revoke)
        self.assertEqual(authority_checks, [asyncio.get_running_loop()])
        stale = replace(intent, actor_id="other-actor", operation_id=str(uuid4()))
        with self.assertRaisesRegex(LibraryError, "board_save_recovery_required"):
            await settle(store, reviewed=stale)
        self.assertEqual(
            await reopened(), (before, {published["id"]: "active", unrelated["id"]: "active"})
        )
        with (
            patch.object(self.store, "_after_commit", side_effect=OSError("synthetic lost reply")),
            self.assertRaises(LibraryError),
        ):
            await settle(store)
        self.assertEqual(
            await reopened(), (after, {published["id"]: "paused", unrelated["id"]: "active"})
        )
        self.assertIsNone(after.preferred)
        self.assertEqual(await self.worker(store.load_intent), intent)
        generation = (await self.worker(self.store.snapshot))["generation"]
        with patch.object(self.store, "_write_state", wraps=self.store._write_state) as write:
            await settle(BoardSettingsStore(store.directory))
        write.assert_not_called()
        self.assertEqual((await self.worker(self.store.snapshot))["generation"], generation)
        self.assertEqual(self.sends, [])

    async def test_hide_retires_admitted_manual_publication_guard(self):
        guard = await self.runtime.publication_guard("synthetic")
        guard()
        self.runtime.target_visible = lambda identity: identity != "synthetic"
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            guard()
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            await self.runtime.publication_guard("synthetic")
        (await self.runtime.publication_guard("other"))()

    async def test_hide_waits_for_an_already_claimed_schedule_before_pausing(self):
        created = await self.create(repeat="daily")
        original = (await self.worker(self.store.snapshot))["entries"][0]
        claimed, _quiet = await self.worker(
            lambda: self.store.claim(created["id"], original["revision"])
        )
        with self.assertRaisesRegex(LibraryError, "schedule_running"):
            await self.runtime.pause_for_visibility({"synthetic"})
        row = (await self.worker(self.store.snapshot))["entries"][0]
        self.assertEqual(row["state"], "claimed")
        await self.worker(
            lambda: self.store.finish(claimed, "published", NOW + timedelta(minutes=1))
        )
        await self.runtime.pause_for_visibility({"synthetic"})
        row = (await self.worker(self.store.snapshot))["entries"][0]
        self.assertEqual((row["state"], row["local"]), ("paused", "2026-10-20T12:01"))

    async def test_converging_schedules_persist_conflict_before_publishing_once_per_target(self):
        await self.create(repeat="daily")
        await self.create(local="2026-10-20T12:01")
        await self.create(local="2026-10-20T12:01", target="other")
        await self.runtime.tick()
        self.now = NOW + timedelta(minutes=1)
        await self.runtime.tick()
        self.sends.clear()
        self.now += timedelta(days=1)
        with patch("custom_components.vestahome.activity.emit_target") as activity:
            await self.runtime.tick()
        self.assertEqual(
            [
                call.kwargs["reason"]
                for call in activity.call_args_list
                if call.args[1] == "schedule_skipped"
            ],
            ["schedule_conflict"],
        )
        self.assertEqual(len(self.sends), 2)
        rows = (await self.worker(self.store.snapshot))["entries"]
        self.assertEqual(
            [
                (row["state"], row["reason"], row["local"])
                for row in rows
                if row["repeat"] == "once"
            ],
            [("missed", "schedule_conflict", "2026-10-20T12:01")],
        )
        self.assertEqual(
            next(row["local"] for row in rows if row["repeat"] == "daily"), "2026-10-21T12:01"
        )
        await self.runtime.tick()
        self.assertEqual(len(self.sends), 2)

    async def test_late_collision_cannot_dispatch_after_clock_moves_back(self):
        await self.create(repeat="daily")
        await self.create(local="2026-10-20T12:01")
        await self.runtime.tick()
        self.now = NOW + timedelta(minutes=1)
        await self.runtime.tick()
        self.sends.clear()

        due = self.now + timedelta(days=1)
        late = due + timedelta(minutes=2)
        # Move back while loading candidates, before the first planning check.
        clock = iter((late,))
        self.runtime.clock = lambda: next(clock, due)
        await self.runtime.tick()
        self.assertEqual(self.sends, [])
        rows = (await self.worker(self.store.snapshot))["entries"]
        self.assertEqual(
            sorted((row["state"], row["reason"], row["local"]) for row in rows),
            [
                ("active", "", "2026-10-21T12:01"),
                ("missed", "late", "2026-10-20T12:01"),
                ("missed", "late", "2026-10-20T12:01"),
            ],
        )
        await self.runtime.tick()
        self.assertEqual(self.sends, [])

    async def test_due_collision_waits_when_clock_moves_back_before_delivery(self):
        await self.create(repeat="daily")
        await self.create(local="2026-10-20T12:01")
        self.now = NOW + timedelta(minutes=1)
        await self.runtime.tick()
        self.sends.clear()
        due = self.now + timedelta(days=1)
        earlier = due - timedelta(seconds=1)
        clock = iter((due, due, earlier, earlier))
        self.runtime.clock = lambda: next(clock, due)
        await self.runtime.tick()
        self.assertEqual(self.sends, [])
        entries = (await self.worker(self.store.snapshot))["entries"]
        self.assertEqual([row["state"] for row in entries], ["active", "active"])
        await self.runtime.tick()
        await self.runtime.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_startup_overdue_and_interrupted_claim_never_send(self):
        await self.create()
        self.now += timedelta(minutes=1, seconds=1)
        self.runtime.advance_due_cutoff()
        await self.runtime.tick()
        state = await self.worker(self.store.snapshot)
        self.assertEqual(state["entries"][0]["reason"], "startup_overdue")
        await self.create(local="2026-10-19T12:02")
        entry = (await self.worker(self.store.snapshot))["entries"][-1]
        await self.worker(lambda: self.store.claim(entry["id"], entry["revision"]))
        await self.runtime.tick()
        self.assertEqual(
            (await self.worker(self.store.snapshot))["entries"][-1]["state"], "uncertain"
        )
        self.assertEqual(self.sends, [])

    async def test_uncertain_delivery_is_not_automatically_retried_and_manual_original_never_replays(
        self,
    ):
        from custom_components.vestahome.attribution_store import PUBLICATION_ACTOR

        await self.create()
        await self.runtime.tick()
        self.failure = DeliveryUncertain()
        self.now += timedelta(minutes=1)
        await self.runtime.tick()
        self.failure = None
        await self.runtime.tick()
        state = await self.worker(self.store.snapshot)
        entry = state["entries"][0]
        self.assertEqual(entry["state"], "uncertain")
        payload = request(
            state,
            "publish_now",
            id=entry["id"],
            revision=entry["revision"],
            override_quiet=False,
            confirm=True,
        )
        publish = self.target.async_publish
        publishers = []

        async def record_publisher(*args, **kwargs):
            publishers.append(PUBLICATION_ACTOR.get())
            await publish(*args, **kwargs)

        self.target.async_publish = record_publisher
        previous = PUBLICATION_ACTOR.set("unrelated-publisher")
        try:
            await self.runtime.manual(json.dumps(payload), publisher="manual-publisher")
            await self.runtime.manual(json.dumps(payload), publisher="manual-publisher")
            self.assertEqual(PUBLICATION_ACTOR.get(), "unrelated-publisher")
        finally:
            PUBLICATION_ACTOR.reset(previous)
        self.assertEqual(publishers, ["manual-publisher"])
        self.assertEqual(len(self.sends), 1)

    async def test_quiet_hours_block_physical_but_not_playground(self):
        await self.create(local="2026-10-19T20:30")
        state = await self.worker(self.store.snapshot)
        policy = default_quiet()
        policy["enabled"] = True
        await self.worker(
            lambda: self.store.mutate(request(state, "quiet", quiet=policy), NOW, "UTC")
        )
        await self.runtime.tick()
        self.now = datetime(2026, 10, 19, 20, 30, tzinfo=UTC)
        await self.runtime.tick()
        self.assertEqual(
            (await self.worker(self.store.snapshot))["entries"][0]["reason"], "quiet_hours"
        )
        self.assertEqual(self.sends, [])
        self.target.virtual = True
        await self.create(local="2026-10-19T20:31")
        self.now += timedelta(minutes=1)
        await self.runtime.tick()
        self.assertEqual(len(self.sends), 1)

    async def test_busy_retries_admission_only_and_late_occurrence_becomes_missed(self):
        await self.create()
        await self.runtime.tick()
        self.failure = OperationBusy()
        self.now += timedelta(minutes=1)
        await self.runtime.tick()
        self.assertEqual((await self.worker(self.store.snapshot))["entries"][0]["state"], "active")
        self.failure = None
        self.now += timedelta(minutes=2)
        await self.runtime.tick()
        self.assertEqual((await self.worker(self.store.snapshot))["entries"][0]["reason"], "late")
        self.assertEqual(self.sends, [])

    async def test_quiet_blocked_manual_action_preserves_schedule_and_original_outcome(self):
        await self.create(local="2026-10-20T20:30")
        state = await self.worker(self.store.snapshot)
        policy = default_quiet()
        policy["enabled"] = True
        await self.worker(
            lambda: self.store.mutate(request(state, "quiet", quiet=policy), NOW, "UTC")
        )
        self.now = datetime(2026, 10, 19, 21, tzinfo=UTC)
        state = await self.worker(self.store.snapshot)
        entry = state["entries"][0]
        run = request(
            state,
            "publish_now",
            id=entry["id"],
            revision=entry["revision"],
            override_quiet=False,
            confirm=True,
        )
        result = json.loads(await self.runtime.manual(json.dumps(run)))
        self.assertEqual(result["publication_outcome"], "blocked")
        self.assertEqual(result["entries"][0]["state"], "active")
        self.assertEqual(result["entries"][0]["local"], entry["local"])
        self.assertEqual(self.sends, [])
        self.assertEqual(
            json.loads(await self.runtime.manual(json.dumps(run)))["publication_outcome"], "blocked"
        )
        state = await self.worker(self.store.snapshot)
        entry = state["entries"][0]
        override = request(
            state,
            "publish_now",
            id=entry["id"],
            revision=entry["revision"],
            override_quiet=True,
            confirm=True,
        )
        self.assertEqual(
            json.loads(await self.runtime.manual(json.dumps(override)))["publication_outcome"],
            "published",
        )
        self.assertEqual(len(self.sends), 1)

    async def test_manual_policy_guard_rechecks_time_target_and_shutdown_at_dispatch(self):
        state = await self.worker(self.store.snapshot)
        policy = default_quiet()
        policy["enabled"] = True
        await self.worker(
            lambda: self.store.mutate(request(state, "quiet", quiet=policy), NOW, "UTC")
        )
        guard = await self.runtime.publication_guard("synthetic")
        self.now = datetime(2026, 10, 19, 21, tzinfo=UTC)
        with self.assertRaisesRegex(ScheduleError, "quiet_hours"):
            guard()
        approved = await self.runtime.publication_guard("synthetic", override=True)
        approved()
        original = self.target
        self.target = SimpleNamespace(closed=False, virtual=False)
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            approved()
        self.target = original
        await self.runtime.close()
        with self.assertRaisesRegex(ScheduleError, "target_unavailable"):
            approved()

    async def test_manual_authority_lost_during_claim_is_blocked_and_never_replayed(self):
        await self.create()
        state = await self.worker(self.store.snapshot)
        entry = state["entries"][0]
        run = request(
            state,
            "publish_now",
            id=entry["id"],
            revision=entry["revision"],
            override_quiet=False,
            confirm=True,
        )
        entered, release = asyncio.Event(), asyncio.Event()
        original = self.runtime.call
        authorized = True

        async def held(method, *args, **kwargs):
            result = await original(method, *args, **kwargs)
            if method == self.store.claim:
                entered.set()
                await release.wait()
            return result

        def authority():
            if not authorized:
                raise ScheduleError("blocked")

        with patch.object(self.runtime, "call", new=held):
            task = asyncio.create_task(self.runtime.manual(json.dumps(run), admission=authority))
            try:
                async with asyncio.timeout(2):
                    await entered.wait()
                authorized = False
            finally:
                release.set()
            result = json.loads(await task)
        self.assertEqual(result["publication_outcome"], "blocked")
        self.assertEqual(result["entries"][0]["state"], "active")
        authorized = True
        replay = json.loads(await self.runtime.manual(json.dumps(run), admission=authority))
        self.assertEqual(replay["publication_outcome"], "blocked")
        self.assertEqual(self.sends, [])

    async def test_shutdown_fences_external_work_but_settles_admitted_claim(self):
        from custom_components.vestahome.library_database import LibraryStorageError
        from custom_components.vestahome.library_host import LibraryHost

        await self.create()
        state = await self.worker(self.store.snapshot)
        entry = state["entries"][0]
        run = request(
            state,
            "publish_now",
            id=entry["id"],
            revision=entry["revision"],
            override_quiet=False,
            confirm=True,
        )
        entered, release = asyncio.Event(), asyncio.Event()
        original = self.runtime.call

        async def held(method, *args, **kwargs):
            result = await original(method, *args, **kwargs)
            if method == self.store.claim:
                entered.set()
                await release.wait()
            return result

        host = LibraryHost(self.library, self.worker)
        host.service, host.scheduler = self.service, self.runtime
        with patch.object(self.runtime, "call", new=held):
            task = asyncio.create_task(self.runtime.manual(json.dumps(run)))
            try:
                async with asyncio.timeout(2):
                    await entered.wait()
                with (
                    patch("custom_components.vestahome.library_host.SHUTDOWN_SECONDS", 0.01),
                    patch("custom_components.vestahome.library_host._LOGGER.error"),
                ):
                    await host.async_stop(None)
                self.assertEqual(host.error, "library_shutdown_incomplete")
                self.assertEqual(self.service.state, "closing")
                with self.assertRaisesRegex(LibraryStorageError, "library_closed"):
                    await self.service.async_storage_diagnostics()
                self.assertFalse(task.cancelled())
            finally:
                release.set()
            await task
            await host._stop_task
        self.assertEqual(self.service.state, "closed")
        self.assertEqual(self.sends, [])
        receipt = next(
            item
            for item in (await self.worker(self.store.snapshot))["receipts"]
            if item["id"] == run["request_id"]
        )
        self.assertEqual(receipt["outcome"], "target_unavailable")

    async def test_manual_authority_is_rechecked_inside_target_dispatch(self):
        await self.create()
        state = await self.worker(self.store.snapshot)
        entry = state["entries"][0]
        run = request(
            state,
            "publish_now",
            id=entry["id"],
            revision=entry["revision"],
            override_quiet=False,
            confirm=True,
        )
        entered, release = asyncio.Event(), asyncio.Event()
        authorized = True

        def authority():
            if not authorized:
                raise ScheduleError("blocked")

        async def held(_message, *, admission, **_options):
            entered.set()
            await release.wait()
            admission()
            self.sends.append("dispatch")

        self.target.async_publish = held
        task = asyncio.create_task(self.runtime.manual(json.dumps(run), admission=authority))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
            authorized = False
        finally:
            release.set()
        result = json.loads(await task)
        self.assertEqual(result["publication_outcome"], "blocked")
        self.assertEqual(self.sends, [])

    async def test_busy_startup_sweep_cannot_turn_overdue_work_into_an_automatic_send(self):
        await self.create()
        self.now += timedelta(minutes=1, seconds=1)
        self.runtime.advance_due_cutoff()
        cutoff = self.runtime.started_at
        with patch.object(self.store, "claim", side_effect=ScheduleError("library_busy")):
            with self.assertRaisesRegex(LibraryError, "library_busy"):
                await self.runtime.tick()
        self.assertEqual(self.runtime.started_at, cutoff)
        await self.runtime.tick()
        self.assertEqual(self.sends, [])
        self.assertEqual(
            (await self.worker(self.store.snapshot))["entries"][0]["reason"], "startup_overdue"
        )
