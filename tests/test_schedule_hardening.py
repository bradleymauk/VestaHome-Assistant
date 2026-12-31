"""Corrupt-ledger admission and finite-calendar completion, with no real providers."""

import asyncio
import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from test_note_schedule_failures import synthetic_clock
from test_scheduling import NOW, definition, request

from custom_components.vestahome import content_backup
from custom_components.vestahome.domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from custom_components.vestahome.domain.connected_scheduling import approved, signature
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.scheduling import (
    LIMIT,
    ScheduleError,
    next_local,
    plan_due_slots,
    recurrence_settlement,
)
from custom_components.vestahome.history_installation import (
    PUBLICATION_DATABASE,
    HistoryInstallation,
)
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_service import LibraryService
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.schedule_wire import dispatch
from tests.test_animation_player import SocketFreeTestLoop


class ScheduleApprovalTests(unittest.TestCase):
    def test_virtual_note_approval_binds_typed_frame_target_and_zone(self):
        frame = NoteMessage.blank()
        canonical = {
            "target_id": VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            "local": "2026-10-19T12:01",
            "message": encode(frame),
            "options": {},
            "zone": "UTC",
        }
        changed = frame.to_data()
        changed["bits"][0][0] = "Heart"
        for repeat in ("once", "daily", "weekly"):
            with self.subTest(repeat=repeat):
                fingerprint = signature(canonical | {"repeat": repeat})
                row = canonical | {
                    "repeat": repeat,
                    "ownership": {"approval": {"definition": fingerprint}},
                }
                self.assertTrue(approved(row))
                self.assertFalse(approved(row | {"zone": "America/New_York"}))
                self.assertFalse(approved(row | {"target_id": str(uuid4())}))
                self.assertFalse(approved(row | {"message": frame.to_data()}))
                self.assertFalse(
                    approved(row | {"message": encode(NoteMessage.from_data(changed))})
                )

        physical = canonical | {
            "target_id": "00000000-0000-0000-0000-000000000861",
            "repeat": "daily",
        }
        self.assertEqual(
            signature(physical), "e86cd6252e3e8b82e3976cf023cfc5ff014da96a18ef474c3b862076ee2831d4"
        )


class ScheduleHardeningTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-schedule-hardening-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = ScheduleStore(self.root / PUBLICATION_DATABASE)
        self.store.initialize()

    def create(self, *, local="2026-10-19T12:01", repeat="daily"):
        value = request(
            self.store.snapshot(),
            id="00000000-0000-0000-0000-000000000861",
            definition=definition(local=local, repeat=repeat),
        )
        self.store.mutate(value, NOW, "UTC")
        return value

    def test_fresh_schema_enforces_one_occurrence_identity_across_targets(self):
        request = self.create()
        before = self.store.snapshot()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """INSERT INTO schedule_occurrences
                         SELECT id,position,'target',?,local_time,occurrence_state,content_kind,definition_id,payload,digest
                         FROM schedule_occurrences WHERE id=?""",
                    (VIRTUAL_NOTE_PLAYBACK_TARGET_ID, request["id"]),
                )
        self.assertEqual(self.store.snapshot(), before)

    def test_scope_cannot_be_reclassified_behind_metadata_or_reopen(self):
        request = self.create()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute(
                "UPDATE schedule_occurrences SET journal_scope='target' WHERE id=?",
                (request["id"],),
            )
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
            self.store.read_entries_metadata()

    def test_interrupted_schedule_enable_keeps_history_and_can_retry(self):
        history = HistoryInstallation(self.root / "fresh-publication.sqlite3")
        original_history_id = history.initialize().store_id
        schedules = ScheduleStore(history._store._path, history=history)
        files_before = set(self.root.iterdir())

        def interrupt():
            raise ScheduleError("interrupted")

        with self.assertRaisesRegex(ScheduleError, "interrupted"):
            schedules.initialize(before_commit=interrupt)
        reopened_history = HistoryInstallation(schedules.path)
        self.assertEqual(reopened_history.validate_startup().store_id, original_history_id)
        reopened_schedules = ScheduleStore(schedules.path, history=reopened_history)
        self.assertEqual(reopened_schedules.snapshot(), {"state": "uninitialized"})
        enabled = reopened_schedules.initialize()
        self.assertNotEqual(enabled["store_id"], original_history_id)
        self.assertEqual(ScheduleStore(schedules.path).snapshot(), enabled)
        self.assertEqual(set(self.root.iterdir()), files_before)

    def test_retired_schedule_schema_is_refused_without_rewriting(self):
        self.create()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("PRAGMA user_version=10")
        data, registration = self.store.path.read_bytes(), self.store.marker.read_bytes()
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
            ScheduleStore(self.store.path).initialize()
        self.assertEqual(self.store.path.read_bytes(), data)
        self.assertEqual(self.store.marker.read_bytes(), registration)

    def test_metadata_lists_and_original_lookup_do_not_select_definition_payloads(self):
        created = self.create()
        connect = self.store.history._store._connect

        def authorize(action, table, column, _schema, _source):
            if (
                action == sqlite3.SQLITE_READ
                and table == "schedule_definitions"
                and column == "payload"
            ):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        def scoped(**options):
            connection = connect(**options)
            connection.set_authorizer(authorize)
            return connection

        with patch.object(self.store.history._store, "_connect", side_effect=scoped):
            page = self.store.read_entries_metadata()
            original = self.store.read_snapshot(original=created["request_id"])
            self.assertEqual([row["id"] for row in page["entries"]], [created["id"]])
            self.assertEqual(original["receipts"][0]["outcome"], "committed")
            with self.assertRaisesRegex(ScheduleError, "schedules_unavailable"):
                self.store.read_snapshot(entry=created["id"])
        self.assertIn("message", self.store.read_snapshot(entry=created["id"])["entries"][0])

    def test_definition_length_drift_breaks_the_list_manifest(self):
        self.create()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("UPDATE schedule_definitions SET payload_size=payload_size+1")
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
            self.store.read_entries_metadata()

    def test_invalid_singleton_refuses_reads_claims_and_mutations_without_repair(self):
        descriptor = self.create()
        state = self.store.snapshot()
        change = request(state, "quiet", quiet={**state["quiet"], "enabled": True})
        for singleton in (0, 2, -1):
            with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
                connection.execute("PRAGMA ignore_check_constraints=ON")
                connection.execute("UPDATE schedule_state SET singleton=?", (singleton,))
            original = self.store.path.read_bytes()
            for operation in (
                self.store.snapshot,
                lambda: self.store.claim(descriptor["id"], 1),
                lambda: self.store.mutate(change, NOW, "UTC"),
            ):
                with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
                    operation()
                self.assertEqual(self.store.path.read_bytes(), original)

    def test_save_refuses_zero_affected_rows_and_transaction_preserves_original(self):
        value = self.store.snapshot()
        value.pop("state")
        original = self.store.path.read_bytes()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM schedule_state")
            with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
                self.store._save(connection, value)
            connection.execute("ROLLBACK")
        self.assertEqual(self.store.path.read_bytes(), original)

    def test_claim_updates_only_its_occurrence_and_detects_a_missing_manifest_row(self):
        first = self.create()
        second = request(
            self.store.snapshot(),
            id="00000000-0000-0000-0000-000000000862",
            definition=definition(local="2026-10-19T12:02"),
        )
        self.store.mutate(second, NOW, "UTC")
        changes, decoded = [], []
        load = json.loads

        def track(payload, **kwargs):
            result = load(payload, **kwargs)
            if "id" in result:
                decoded.append(result["id"])
            return result

        with (
            patch.object(
                self.store,
                "_before_commit",
                side_effect=lambda connection: changes.append(connection.total_changes),
            ),
            patch("custom_components.vestahome.schedule_store.json.loads", side_effect=track),
        ):
            self.store.claim(first["id"], 1)
        self.assertEqual(changes, [2])
        self.assertEqual(decoded, [first["id"], first["id"]])
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute(
                "DELETE FROM schedule_occurrences WHERE id=?",
                (second["id"],),
            )
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
            self.store.snapshot()
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
            self.store.read_snapshot(entry=first["id"])

    def test_indexed_due_candidates_keep_ledger_order_and_future_claims(self):
        from custom_components.vestahome.schedule_rows import due_occurrences

        first = self.create()
        future = request(
            self.store.snapshot(),
            id="00000000-0000-0000-0000-000000000862",
            definition=definition(local="2026-10-22T12:01")
            | {"message": encode(NoteMessage.blank())},
        )
        self.store.mutate(future, NOW, "UTC")
        later = request(
            self.store.snapshot(),
            id="00000000-0000-0000-0000-000000000863",
            definition=definition(local="2026-10-23T12:01"),
        )
        self.store.mutate(later, NOW, "UTC")
        now = datetime(2026, 10, 19, 12, 1, tzinfo=UTC)
        # Exercise the production SQL. Both sizes of frame above belong to
        # the executor. Neither should appear in the target journal.
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as db:
            for scope, expected in (("executor", [first["id"]]), ("target", [])):
                statements = []
                db.set_trace_callback(statements.append)
                found = due_occurrences(db, "main", before="2026-10-19T12:01", scope=scope)
                db.set_trace_callback(None)
                self.assertEqual([row[0] for row in found], expected)
                (query,) = statements
                plan = [row[-1] for row in db.execute("EXPLAIN QUERY PLAN " + query)]
                self.assertEqual(sum("USING INDEX schedule_due" in step for step in plan), 2, plan)
        self.assertEqual([row["id"] for row in self.store.read_due(now)["entries"]], [first["id"]])
        self.store.claim(future["id"], 1)
        candidates = ScheduleStore(self.store.path).read_due(now)["entries"]
        self.assertEqual(
            [(row["id"], row["state"]) for row in candidates],
            [(first["id"], "active"), (future["id"], "claimed")],
        )
        self.assertEqual(
            list(plan_due_slots(candidates, now, lambda: now)),
            list(plan_due_slots(self.store.snapshot()["entries"], now, lambda: now)),
        )

    def test_due_index_drift_cannot_hide_an_occurrence_from_admission(self):
        occurrence = self.create()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute(
                "UPDATE schedule_occurrences SET local_time='2026-12-31T00:00' WHERE id=?",
                (occurrence["id"],),
            )
        damaged = self.store.path.read_bytes()
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
            self.store.read_due(NOW)
        self.assertEqual(self.store.path.read_bytes(), damaged)

    def test_occurrences_share_an_immutable_definition_until_the_last_reference_is_removed(self):
        first = self.create()
        second = request(
            self.store.snapshot(),
            id=str(uuid4()),
            definition=definition(local="2026-10-19T12:02", repeat="daily"),
        )
        self.store.mutate(second, NOW, "UTC")

        def raw_definitions():
            with closing(self.store._connect(readonly=True)) as connection:
                return connection.execute("SELECT id,payload FROM schedule_definitions").fetchall()

        original = raw_definitions()
        self.assertEqual(len(original), 1)
        claim, _ = self.store.claim(first["id"], 1)
        self.store.finish(claim, "published", datetime(2026, 10, 19, 12, 1, tzinfo=UTC))
        self.assertEqual(raw_definitions(), original)
        for occurrence in (first["id"], second["id"]):
            self.store.mutate(
                request(self.store.snapshot(), "delete", id=occurrence, confirm=True), NOW, "UTC"
            )
            self.assertEqual(raw_definitions(), original if occurrence == first["id"] else [])

    def test_manual_claim_and_completion_keep_unrelated_rows_and_original_order(self):
        first = self.create(repeat="once")
        future = request(
            self.store.snapshot(),
            id=str(uuid4()),
            definition=definition(local="2026-10-22T12:01"),
        )
        self.store.mutate(future, NOW, "UTC")
        state = self.store.snapshot()
        oldest = state["receipts"][0]["id"]

        def fill(value):
            value["receipts"].extend(
                {"id": str(uuid4()), "fingerprint": "0" * 64, "outcome": "committed"}
                for _ in range(256 - len(value["receipts"]))
            )

        self.store._run(fill, write=True)
        manual = request(
            state,
            "publish_now",
            id=first["id"],
            revision=1,
            override_quiet=False,
            confirm=True,
        )
        decoded = []
        load = json.loads

        def track(payload, **kwargs):
            row = load(payload, **kwargs)
            if "id" in row and "object_pairs_hook" in kwargs:
                decoded.append(row["id"])
            return row

        def untouched():
            with closing(self.store._connect(readonly=True)) as connection:
                return connection.execute(
                    "SELECT position,digest FROM schedule_occurrences WHERE id=?",
                    (future["id"],),
                ).fetchone()

        before = untouched()
        with patch("custom_components.vestahome.schedule_store.json.loads", side_effect=track):
            captured, _ = self.store.claim(first["id"], 1, manual=True, request=manual)
            self.assertEqual(decoded, [first["id"]])
            decoded.clear()
            self.store.finish(captured, "published", datetime(2026, 10, 19, 12, 1, tzinfo=UTC))
            self.assertEqual(decoded, [first["id"], manual["request_id"]])
        reopened = ScheduleStore(self.store.path)
        state = reopened.snapshot()
        self.assertEqual(len(state["receipts"]), 256)
        self.assertNotIn(oldest, {row["id"] for row in state["receipts"]})
        self.assertEqual(state["receipts"][-1]["outcome"], "published")
        self.assertEqual(state["receipts"][-1]["id"], manual["request_id"])
        self.assertIsNone(reopened.claim(first["id"], 1, manual=True, request=manual)[0])
        reopened.mutate(request(state, "quiet", quiet=state["quiet"]), NOW, "UTC")
        self.assertEqual(untouched(), before)

    def test_completion_retains_the_latest_missed_occurrences_at_capacity(self):
        descriptor = self.create(repeat="once")
        missed = [str(uuid4()) for _ in range(LIMIT)]

        def fill(value):
            source = value["entries"][0]
            value["entries"].extend(
                {
                    **source,
                    "id": key,
                    "local": "2026-10-18T12:00" if index == 0 else "2026-10-19T12:00",
                    "state": "missed",
                    "reason": "late",
                }
                for index, key in enumerate(missed)
            )

        self.store._run(fill, write=True)
        captured, _ = self.store.claim(descriptor["id"], 1)
        self.store.finish(captured, "delivery_uncertain", NOW)
        rows = ScheduleStore(self.store.path).snapshot()["entries"]
        self.assertEqual([row["id"] for row in rows], [descriptor["id"], *missed[1:]])
        self.assertEqual(rows[0]["state"], "uncertain")

    def test_scoped_reads_decode_only_selected_payloads_and_preserve_wire_outcomes(self):
        first = self.create()
        state = self.store.snapshot()
        second = request(
            state,
            id="00000000-0000-0000-0000-000000000862",
            definition=definition(local="2026-10-19T12:02"),
        )
        self.store.mutate(second, NOW, "UTC")
        state = self.store.snapshot()
        decoded = []
        load = json.loads

        def track(payload, **kwargs):
            row = load(payload, **kwargs)
            if "id" in row and ("revision" in row or "fingerprint" in row):
                decoded.append(row["id"])
            return row

        with patch("custom_components.vestahome.schedule_store.json.loads", side_effect=track):
            point = {
                "op": "get",
                "store_id": state["store_id"],
                "generation": str(state["generation"]),
                "id": first["id"],
            }
            response = load(dispatch(self.store, json.dumps(point), "UTC"))
            self.assertEqual(response["entry"], state["entries"][0])
            self.assertEqual(decoded, [first["id"]])
            decoded.clear()
            receipt = self.store.read_snapshot(original=second["request_id"])
            self.assertEqual(receipt["receipts"], [state["receipts"][1]])
            self.assertEqual(receipt["entries"], [])
            self.assertEqual(decoded, [second["request_id"]])
            decoded.clear()
            listed = self.store.read_snapshot(entries=True)
            self.assertEqual(listed["entries"], state["entries"])
            self.assertEqual(listed["receipts"], [])
            self.assertEqual(decoded, [first["id"], second["id"]])

        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute(
                "UPDATE schedule_originals SET payload='{}' WHERE id=?",
                (second["request_id"],),
            )
        with self.assertRaisesRegex(ScheduleError, "invalid_schedule_store"):
            self.store.read_snapshot(original=second["request_id"])

    def test_corrupt_schedule_singleton_prevents_sealing_the_execution_database(self):
        from tests.test_content_backup import current_installation

        installation = current_installation(self.root)
        installation._create_catalog()
        content_backup.backup(self.root, self.root / "before-corruption")
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("PRAGMA ignore_check_constraints=ON")
            connection.execute("UPDATE schedule_state SET singleton=2")
        destination = self.root / "backup"
        with self.assertRaises(content_backup.BackupError):
            content_backup.backup(self.root, destination)
        self.assertFalse(destination.exists())

    def test_next_recurrence_exhausts_only_after_the_final_representable_occurrence(self):
        for repeat, local, now, expected in (
            ("daily", "9999-12-31T12:01", NOW, None),
            ("weekly", "9999-12-25T12:01", NOW, None),
            ("daily", "9999-12-30T12:01", NOW, "9999-12-31T12:01"),
            ("weekly", "9999-12-24T12:01", NOW, "9999-12-31T12:01"),
            ("daily", "9999-12-30T12:01", datetime(9999, 12, 31, 23, 59, tzinfo=UTC), None),
        ):
            with self.subTest(repeat=repeat, local=local, now=now):
                self.assertEqual(
                    next_local({"repeat": repeat, "local": local, "zone": "UTC"}, now), expected
                )

    def test_settlement_retains_elapsed_first_fold_before_the_repeated_local_time(self):
        timezone = synthetic_clock()
        row = {"local": "2026-10-24T01:30", "repeat": "daily", "zone": timezone.key}
        now = datetime(2026, 10, 25, 1, 15, tzinfo=UTC)
        with patch("custom_components.vestahome.domain.scheduling.ZoneInfo", return_value=timezone):
            upcoming, elapsed = recurrence_settlement(row, now, delivered=False)
        self.assertEqual(upcoming, "2026-10-26T01:30")
        self.assertEqual(elapsed, ["2026-10-24T01:30", "2026-10-25T01:30"])

    def test_calendar_exhaustion_commits_published_manual_receipt_and_removes_finished_job(self):
        for repeat in ("daily", "weekly"):
            self.create(local="9999-12-31T12:01", repeat=repeat)
            state = self.store.snapshot()
            entry = state["entries"][0]
            manual = request(
                state,
                "publish_now",
                id=entry["id"],
                revision=entry["revision"],
                override_quiet=False,
                confirm=True,
            )
            captured, _ = self.store.claim(
                entry["id"], entry["revision"], manual=True, request=manual
            )
            self.store.finish(captured, "published", NOW)
            completed = ScheduleStore(self.store.path).snapshot()
            self.assertEqual(completed["entries"], [])
            self.assertEqual(completed["receipts"][-1]["outcome"], "published")
            self.assertEqual(
                self.store.claim(entry["id"], entry["revision"], manual=True, request=manual)[0],
                None,
            )

    def test_calendar_exhaustion_retains_uncertain_occurrence_and_allows_explicit_delete(self):
        for outcome in ("interrupted", "delivery_uncertain"):
            self.create(local="9999-12-31T12:01")
            entry = self.store.snapshot()["entries"][0]
            captured, _ = self.store.claim(entry["id"], entry["revision"])
            self.store.finish(captured, outcome, NOW)
            state = ScheduleStore(self.store.path).snapshot()
            final = state["entries"][0]
            self.assertEqual(
                (final["state"], final["reason"], final["repeat"], final["claim"]),
                ("uncertain", outcome, "once", None),
            )
            self.assertEqual(final["message"], entry["message"])
            self.store.mutate(request(state, "delete", id=entry["id"], confirm=True), NOW, "UTC")
            self.assertEqual(self.store.snapshot()["entries"], [])


class ScheduleHardeningRuntimeTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def asyncSetUp(self):
        temporary = TemporaryDirectory(prefix="vestahome-schedule-runtime-hardening-")
        self.addCleanup(temporary.cleanup)
        # Library startup must exclusively create the shared storage directory.
        root = Path(temporary.name) / "content"
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        publication = root / PUBLICATION_DATABASE
        history = HistoryInstallation(publication)
        self.store = ScheduleStore(publication, history=history)
        self.library = InstallationRepository(root / "library.sqlite3")
        self.service = LibraryService(
            self.library, self.worker, history=history, schedules=self.store
        )
        self.addAsyncCleanup(self.service.async_close)
        await self.service.async_start()
        await self.worker(self.store.initialize)
        self.sends = 0

        async def publish(_message, *, admission=None, **_options):
            if admission:
                admission()
            self.sends += 1

        target = SimpleNamespace(closed=False, virtual=True, async_publish=publish)
        self.runtime = ScheduleRuntime(
            self.service, lambda _: target, lambda: "UTC", clock=lambda: NOW.replace(minute=2)
        )
        self.addAsyncCleanup(self.runtime.close)

    async def worker(self, call):
        future = self.pool.submit(call)
        async with asyncio.timeout(5):
            while not future.done():
                await asyncio.sleep(0.001)
        return future.result()

    async def create(self, *, local="2026-10-19T12:01"):
        state = await self.worker(self.store.snapshot)
        descriptor = request(
            state,
            id="00000000-0000-0000-0000-000000000862",
            definition=definition(local=local, repeat="daily"),
        )
        await self.worker(lambda: self.store.mutate(descriptor, NOW, "UTC"))
        return descriptor

    async def test_corrupt_singleton_never_dispatches_on_tick_or_explicit_publish(self):
        descriptor = await self.create()
        state = await self.worker(self.store.snapshot)

        def corrupt():
            with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
                connection.execute("PRAGMA ignore_check_constraints=ON")
                connection.execute("UPDATE schedule_state SET singleton=2")

        await self.worker(corrupt)
        for _ in range(2):
            with self.assertRaisesRegex(LibraryError, "invalid_schedule_store"):
                await self.runtime.tick()
        manual = request(
            state,
            "publish_now",
            id=descriptor["id"],
            revision=1,
            override_quiet=False,
            confirm=True,
        )
        with self.assertRaisesRegex(LibraryError, "invalid_schedule_store"):
            await self.runtime.manual(json.dumps(manual))
        self.assertEqual(self.sends, 0)

    async def test_restart_reconciles_final_calendar_claim_without_sending_or_getting_stuck(self):
        descriptor = await self.create(local="9999-12-31T12:01")
        await self.worker(lambda: self.store.claim(descriptor["id"], 1))
        await self.runtime.tick()
        state = await self.worker(self.store.snapshot)
        self.assertEqual(
            (state["entries"][0]["state"], state["entries"][0]["claim"]), ("uncertain", None)
        )
        await self.runtime.tick()
        self.assertEqual(await self.worker(self.store.snapshot), state)
        self.assertEqual(self.sends, 0)
