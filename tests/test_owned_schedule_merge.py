"""Automatic private schedule handoff with a real disposable ledger and fake host."""

import asyncio
import io
import json
import struct
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.scheduling import ScheduleError, default_quiet
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.owned_merge_host import request as merge_request
from custom_components.vestahome.owned_merge_schedule import request
from custom_components.vestahome.owned_merge_wire import parse
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.test_connected_library import ConnectedLibraryFixture, Fence
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_owned_merge import bound_operation


class AutomaticScheduleMergeTests(ConnectedLibraryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown, wait=True)
        spring = int(datetime(2026, 3, 29, 1, tzinfo=UTC).timestamp())
        autumn = int(datetime(2026, 10, 25, 1, tzinfo=UTC).timestamp())
        data = b"TZif\0" + b"\0" * 15 + struct.pack(">6l", 0, 0, 0, 2, 2, 8)
        data += struct.pack(">2l", spring, autumn) + bytes((1, 0))
        data += struct.pack(">lbb", 0, 0, 0) + struct.pack(">lbb", 3600, 1, 4) + b"STD\0DST\0"
        synthetic = ZoneInfo.from_file(io.BytesIO(data), key="Synthetic/Clock")
        zones = patch(
            "custom_components.vestahome.domain.scheduling.ZoneInfo", return_value=synthetic
        )
        zones.start()
        self.addCleanup(zones.stop)
        self.collection = self.request("alice", "policy")["collection"]
        self.target = str(uuid4())
        self.ledger = ScheduleStore(self.directory / "schedules.sqlite3")
        self.settings = SimpleNamespace(context=("coordinator-a", "history-a", self.collection))

        async def policy(admission):
            admission()
            return self.settings, default_quiet(), "Synthetic/Clock"

        self.scheduler = SimpleNamespace(
            store=self.ledger,
            policy=policy,
            targets=lambda _: [dict(id=self.target, name="Board", special_bit="Heart")],
            settings=SimpleNamespace(
                host=SimpleNamespace(execution_epoch=1, paused=False, closed=False)
            ),
        )

        async def call(action):
            future = self.pool.submit(action)
            async with asyncio.timeout(5):
                while not future.done():
                    await asyncio.sleep(0.001)
            return future.result()

        self.host = SimpleNamespace(
            merge_recovery_reports={},
            library=SimpleNamespace(
                connected_schedules=self.scheduler, connected_rotations=object()
            ),
            repository=self.repository,
            _call=call,
        )
        self.context = self.call(
            dict(version=2, op="merge_schedule_prepare", collection=self.collection)
        )

    def call(self, value, actor="alice"):
        captured = SimpleNamespace(
            access=self.authority.capture(self.actors[actor]), request=parse(value)
        )
        return asyncio.run(
            request(self.host, captured, lambda: None, Fence()), loop_factory=PollingWorkerLoop
        )

    def connected(self, value, actor, fence=None):
        fence = Fence() if fence is None else fence
        captured = dispatch(
            self.repository, self.authority, self.actors[actor], json.dumps(value), fence
        )
        response = asyncio.run(
            merge_request(self.host, captured, lambda: None, fence),
            loop_factory=PollingWorkerLoop,
        )
        return json.loads(response)["result"]

    def payload(self, *, local="2040-10-02T09:00"):
        operation = str(uuid4())
        return dict(
            version=2,
            op="merge_apply",
            collection=self.collection,
            source=str(uuid4()),
            identity=str(uuid4()),
            kind="schedule",
            operation=operation,
            entry=dict(
                name="Daily board",
                target=self.target,
                local=local,
                repeat="daily",
                message=self.message,
                missed=False,
                store=self.context["store_id"],
                executor=self.context["executor"],
                zone=self.context["time_zone"],
                fence=operation,
            ),
        )

    def rotation_payload(self, source=None):
        from uuid import UUID

        from custom_components.vestahome.domain.message import LogicalMessage
        from custom_components.vestahome.domain.publication_content import encode
        from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry

        value = self.payload()
        value["op"] = "merge_metadata_apply"
        value["entry"]["message"] = encode(
            BoardRotation(
                tuple(
                    RotationEntry(
                        uuid4(),
                        UUID(source or "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"),
                        LogicalMessage.blank(),
                    )
                    for _ in range(2)
                )
            )
        )
        return value

    def test_resolution_fences_late_schedule_apply_and_preserves_committed_receipt(self):
        for already_committed in (False, True):
            with self.subTest(already_committed=already_committed):
                value = self.payload()
                value["operation"] = value["entry"]["fence"] = bound_operation()
                resolution = {key: field for key, field in value.items() if key != "entry"}
                resolution["op"] = "merge_resolve"
                committed = self.call(value) if already_committed else None
                result = self.call(resolution)
                self.assertEqual(result, self.call(resolution | {"op": "merge_original"}))
                self.assertEqual(result, self.call(resolution))
                if committed is not None:
                    self.assertEqual(committed, result)
                else:
                    self.assertEqual("merge_operation_closed", result["reason"])
                    with self.assertRaisesRegex(ScheduleError, "schedules_unavailable"):
                        self.call(value)
                    self.assertFalse(self.snapshot()["entries"])

    def test_controller_closes_legacy_rotation_schedule_and_client_reads_it_after_reopen(self):
        value = self.rotation_payload()
        original = {key: field for key, field in value.items() if key != "entry"}
        original["op"] = "merge_metadata_original"
        closure = original | {"op": "merge_metadata_legacy_close", "client": "alice"}
        self.assertIsNone(self.connected(original, "alice"))
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.connected(closure, "alice")
        self.assertEqual({"state": "held"}, self.connected(closure, "controller"))

        self.scheduler.store = ScheduleStore(self.directory / "schedules.sqlite3")
        receipt = self.connected(original, "alice")
        self.assertEqual("merge_operation_closed", receipt["reason"])
        self.assertEqual({"state": "held"}, self.connected(closure, "controller"))
        self.assertEqual(receipt, self.connected(original, "alice"))
        with self.assertRaisesRegex(ScheduleError, "schedules_unavailable"):
            self.connected(value, "alice")
        self.assertFalse(self.snapshot()["entries"])

    def test_controller_legacy_close_checks_exact_actor_and_preserves_commit(self):
        value = self.payload()
        committed = self.connected(value, "alice")
        original = {key: field for key, field in value.items() if key != "entry"}
        original["op"] = "merge_original"
        closure = original | {"op": "merge_legacy_close", "client": "alice"}
        with self.assertRaisesRegex(ScheduleError, "schedules_unavailable"):
            self.connected(closure | {"client": "bob"}, "controller")
        with self.assertRaisesRegex(ScheduleError, "schedules_unavailable"):
            self.connected(closure | {"identity": str(uuid4())}, "controller")
        with self.assertRaisesRegex(LibraryError, "invalid_operation"):
            self.connected(closure | {"operation": bound_operation()}, "controller")
        self.assertEqual({"state": "committed"}, self.connected(closure, "controller"))
        self.assertEqual(committed, self.connected(original, "alice"))

    def test_browser_reviews_authenticated_legacy_lookup_and_closes_exact_category(self):
        original = dict(
            version=2,
            op="merge_original",
            collection=self.collection,
            source=str(uuid4()),
            kind="category",
            operation=str(uuid4()),
            identity=str(uuid4()),
        )
        listing = dict(version=2, op="merge_legacy_reviews")
        self.assertEqual({"reviews": []}, self.connected(listing, "controller"))
        self.assertIsNone(self.connected(original | {"operation": bound_operation()}, "alice"))
        self.assertEqual({"reviews": []}, self.connected(listing, "controller"))
        self.assertIsNone(self.connected(original, "alice"))
        (row,) = self.connected(listing, "controller")["reviews"]
        self.assertEqual(
            (row["computer"], row["kind"], row["operation"]),
            ("alice", "category", original["operation"]),
        )
        self.assertIsNone(self.connected(original, "alice"))
        self.assertEqual({"reviews": [row]}, self.connected(listing, "controller"))
        confirm = dict(version=2, op="merge_legacy_confirm", review=row["review"])
        for request_value in (listing, confirm):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.connected(request_value, "bob")
        self.assertEqual({"state": "held", "closed": True}, self.connected(confirm, "controller"))
        self.assertEqual({"reviews": []}, self.connected(listing, "controller"))
        self.assertEqual("merge_operation_closed", self.connected(original, "alice")["reason"])

    def test_browser_legacy_review_preserves_receipt_that_arrived_after_listing(self):
        value = self.payload()
        original = {key: field for key, field in value.items() if key != "entry"}
        self.assertIsNone(self.connected(original | {"op": "merge_original"}, "alice"))
        (row,) = self.connected(dict(version=2, op="merge_legacy_reviews"), "controller")["reviews"]
        committed = self.connected(value, "alice")
        confirm = dict(version=2, op="merge_legacy_confirm", review=row["review"])
        self.assertEqual(
            {"state": "committed", "closed": False}, self.connected(confirm, "controller")
        )
        self.assertEqual(committed, self.connected(original | {"op": "merge_original"}, "alice"))

    def test_controller_legacy_close_rolls_back_when_commit_fence_refuses(self):
        class RefusedFence:
            def claim(self):
                raise LibraryError("connected_policy_changed")

        history = HistoryRepository(self.directory / "history.sqlite3")
        history.create()
        self.host.library.service = SimpleNamespace(_history_owner=lambda: history)
        notices = []
        self.repository._refresh_notify = history._refresh_notify = notices.append
        for kind in ("board", "history"):
            with self.subTest(kind=kind):
                notices.clear()
                original = dict(
                    version=2,
                    op="merge_original",
                    collection=self.collection,
                    source=str(uuid4()),
                    identity=str(uuid4()),
                    operation=str(uuid4()),
                    kind=kind,
                )
                closure = original | {"op": "merge_legacy_close", "client": "alice"}
                with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
                    self.connected(closure, "controller", RefusedFence())
                self.assertFalse(notices)
                self.assertIsNone(self.connected(original, "alice"))
                self.assertEqual({"state": "held"}, self.connected(closure, "controller"))
                self.assertEqual([("history" if kind == "history" else "library",)], notices)
                receipt = self.connected(original, "alice")
                self.assertEqual("merge_operation_closed", receipt["reason"])
                if kind == "history":
                    self.assertFalse(receipt["retained"])
                    self.assertFalse(history.list_metadata()[1])

    def test_blank_rotation_schedule_import_requires_no_board_merge_and_never_dispatches(self):
        from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID

        value = self.rotation_payload(str(BLANK_SOURCE_ID))
        result = self.call(value)
        self.assertEqual(result["state"], "committed")
        entry = self.snapshot()["entries"][0]
        self.assertEqual(
            [row["board"] for row in entry["message"]["definition"]["entries"]],
            [str(BLANK_SOURCE_ID), str(BLANK_SOURCE_ID)],
        )
        self.assertEqual(value["entry"]["message"], entry["message"])
        self.assertEqual(result, self.call(value))
        self.assertEqual(len(self.snapshot()["entries"]), 1)
        self.assertIsNone(entry["claim"])

    def test_rotation_import_reopens_recovers_original_and_never_duplicates_job(self):
        value = self.rotation_payload()
        result = self.call(value)
        entry = self.snapshot()["entries"][0]
        self.assertTrue(entry["ownership"]["private"])
        self.assertEqual("alice", entry["ownership"]["creator"])
        self.assertEqual(value["entry"]["message"], entry["message"])
        self.assertIn("source_generation", entry)
        self.ledger = ScheduleStore(self.directory / "schedules.sqlite3")
        self.scheduler.store = self.ledger
        original = {
            key: value[key]
            for key in ("version", "collection", "source", "kind", "identity", "operation")
        } | {"op": "merge_metadata_original"}
        self.assertEqual(result, self.call(original))
        self.assertEqual(result, self.call(value))
        self.assertEqual(1, len(self.snapshot()["entries"]))
        self.assertIsNone(entry["claim"])

    def test_rotation_import_remaps_actual_board_origin_before_private_handoff(self):
        from custom_components.vestahome.owned_merge import board

        value = self.rotation_payload(str(uuid4()))
        identity = value["entry"]["message"]["definition"]["entries"][0]["board"]
        incoming = dict(
            version=2,
            op="merge_metadata_apply",
            collection=self.collection,
            source=value["source"],
            kind="board",
            identity=identity,
            operation=str(uuid4()),
            entry=dict(
                name="Incoming",
                category="Saved",
                category_origin=None,
                captured_utc="2026-10-01T12:00:00.0000000Z",
                deleted=False,
                deleted_utc=None,
                creator="self",
                message=self.message,
                tags=[],
            ),
        )
        access = self.authority.capture(self.actors["alice"])
        result = self.pool.submit(
            board, self.repository, access, parse(incoming), Fence().claim
        ).result(timeout=5)
        self.call(value)
        content = self.snapshot()["entries"][0]["message"]
        self.assertEqual(result["canonical"], content["definition"]["entries"][0]["board"])
        self.assertNotEqual(identity, result["canonical"])
        self.assertEqual(
            value["entry"]["message"]["definition"]["frequency_minutes"],
            content["definition"]["frequency_minutes"],
        )

    def test_missing_or_peer_private_rotation_sources_hold_and_preserve_definition(self):
        from custom_components.vestahome.domain.connected_access import COLOR_FIELD

        private = self.create("bob", "Other private", private=True)
        for source in (str(uuid4()), private["id"], COLOR_FIELD):
            value = self.rotation_payload(source)
            result = self.call(value)
            self.assertEqual("held", result["state"])
            self.assertEqual("merge_schedule_source", result["reason"])
            self.assertEqual([], self.snapshot()["entries"])
            self.assertEqual(source, value["entry"]["message"]["definition"]["entries"][0]["board"])

    def test_typed_rotation_requires_metadata_carrier_and_exact_shape(self):
        value = self.rotation_payload()
        with self.assertRaises(LibraryError):
            parse(value | {"op": "merge_apply"})
        single = self.payload()
        with self.assertRaises(LibraryError):
            parse(single | {"op": "merge_metadata_apply"})
        value["entry"]["private"] = False
        with self.assertRaises(LibraryError):
            parse(value)

    def snapshot(self):
        return self.pool.submit(self.ledger.snapshot).result(timeout=5)

    def test_note_schedule_handoff_preserves_transition_and_refuses_flagship_strategy(self):
        from custom_components.vestahome.domain.message import NoteMessage
        from custom_components.vestahome.domain.publication_content import encode

        self.scheduler.targets = lambda _: [
            dict(id=self.target, name="Note", special_bit="Heart", product="Note")
        ]
        value = self.payload()
        frame = encode(NoteMessage.blank())
        options = {"strategy": "reverse-column", "step_size": 2, "step_interval_ms": 25}
        value["entry"].update(message=frame, options=options)
        self.call(value)
        self.assertEqual(self.snapshot()["entries"][0]["options"], options)

        unsupported = self.payload()
        unsupported["entry"].update(message=frame, options={"strategy": "edges-to-center"})
        with self.assertRaises(ScheduleError):
            self.call(unsupported)
        self.assertEqual(len(self.snapshot()["entries"]), 1)

    def test_flagship_schedule_handoff_preserves_reviewed_transition(self):
        value = self.payload()
        options = {"strategy": "edges-to-center", "step_size": 2, "step_interval_ms": 25}
        value["entry"]["options"] = options
        self.call(value)
        self.call(value)
        entries = self.snapshot()["entries"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["options"], options)

    def test_private_default_shared_zone_and_reconnect_have_one_executor(self):
        value = self.payload()
        result = self.call(value)
        state = self.snapshot()
        self.assertEqual(1, len(state["entries"]))
        entry = state["entries"][0]
        self.assertTrue(entry["ownership"]["private"])
        self.assertEqual("alice", entry["ownership"]["creator"])
        self.assertEqual("2040-10-02T09:00", entry["local"])
        self.assertEqual("Synthetic/Clock", entry["zone"])
        self.assertIsNone(entry["claim"])
        self.assertEqual(result, self.call(value))
        original = {
            key: value[key]
            for key in ("version", "collection", "source", "kind", "identity", "operation")
        } | {"op": "merge_original"}
        self.assertEqual(result, self.call(original))
        self.assertEqual(1, len(self.snapshot()["entries"]))

    def test_deleted_job_origin_never_resurrects_after_stale_reconnect(self):
        value = self.payload()
        result = self.call(value)

        def remove(row):
            row["entries"] = []
            row["generation"] += 1

        self.pool.submit(
            partial(self.ledger._run, remove, write=True, before_commit=lambda: None)
        ).result(timeout=5)
        operation = str(uuid4())
        repeated = value | {"operation": operation, "entry": value["entry"] | {"fence": operation}}
        self.assertEqual(result["canonical"], self.call(repeated)["canonical"])
        self.assertEqual([], self.snapshot()["entries"])

    def test_wrong_target_and_dst_ambiguity_hold_without_job_or_send(self):
        value = self.payload()
        value["entry"]["target"] = str(uuid4())
        self.assertEqual("merge_schedule_target", self.call(value)["reason"])
        self.assertEqual(
            "merge_schedule_time", self.call(self.payload(local="2026-10-25T01:30"))["reason"]
        )
        self.assertEqual([], self.snapshot()["entries"])

    def test_shared_zone_change_retires_frozen_candidate(self):
        value = self.payload()
        value["entry"]["zone"] = "Other/Zone"
        self.assertEqual("merge_schedule_context", self.call(value)["reason"])
        self.assertEqual([], self.snapshot()["entries"])

    def test_elapsed_local_clock_becomes_missed_without_publication(self):
        result = self.call(self.payload(local="2000-01-01T09:00"))
        self.assertEqual("committed", result["state"])
        self.assertEqual("missed", self.snapshot()["entries"][0]["state"])

    def test_other_group_cannot_claim_original_or_source(self):
        value = self.payload()
        self.call(value)
        with self.assertRaises(LibraryError):
            self.call(value, "bob")
        original = {
            key: value[key]
            for key in ("version", "collection", "source", "kind", "identity", "operation")
        } | {"op": "merge_original"}
        with self.assertRaises(LibraryError):
            self.call(original, "bob")

    def test_sqlite_backup_reopens_with_origins_and_actor_bound_receipts(self):
        import shutil
        import sqlite3
        from contextlib import closing

        value = self.payload()
        outcome = self.call(value)
        copied = ScheduleStore(self.directory / "copied-schedules.sqlite3")

        def backup():
            with (
                closing(sqlite3.connect(self.ledger.path)) as source,
                closing(sqlite3.connect(copied.path)) as target,
            ):
                source.backup(target)
            shutil.copyfile(self.ledger.marker, copied.marker)

        self.pool.submit(backup).result(timeout=5)
        self.ledger = copied
        self.scheduler.store = copied
        original = {
            key: value[key]
            for key in ("version", "collection", "source", "kind", "identity", "operation")
        } | {"op": "merge_original"}
        self.assertEqual(outcome, self.call(original))
        self.assertEqual(1, len(self.snapshot()["entries"]))

    def test_commit_refusal_cannot_partially_install_job_or_origin(self):
        value = self.payload()
        with patch.object(Fence, "claim", side_effect=LibraryError("synthetic_refusal")):
            with self.assertRaises(LibraryError):
                self.call(value)
        self.assertEqual([], self.snapshot()["entries"])
        original = {
            key: value[key]
            for key in ("version", "collection", "source", "kind", "identity", "operation")
        } | {"op": "merge_original"}
        self.assertIsNone(self.call(original))

    def test_tampered_original_identity_is_rejected_without_reset(self):
        from custom_components.vestahome.domain.scheduling import ScheduleError

        value = self.payload()
        self.call(value)

        def corrupt(row):
            row["merges"]["operations"][value["operation"]]["result"]["identity"] = str(uuid4())
            row["generation"] += 1

        with self.assertRaises(ScheduleError):
            self.pool.submit(
                partial(self.ledger._run, corrupt, write=True, before_commit=lambda: None)
            ).result(timeout=5)
        self.assertEqual(1, len(self.snapshot()["entries"]))

    def test_shared_clock_recurrence_privacy_and_disposition_recipes(self):
        import json
        from pathlib import Path

        corpus = json.loads(
            (
                Path(__file__).resolve().parents[1]
                / "contracts/spec/test-vectors/owned-merge-schedule-clocks-v1.json"
            ).read_text(encoding="utf-8")
        )
        for case in corpus["cases"]:
            with self.subTest(case=case["name"]):
                value = self.payload(local=case["local"])
                value["entry"]["repeat"] = case["repeat"]
                result = self.call(value)
                if case["expected_state"] == "held":
                    self.assertEqual("held", result["state"])
                    continue
                entry = next(
                    row for row in self.snapshot()["entries"] if row["id"] == result["canonical"]
                )
                self.assertEqual(case["expected_state"], entry["state"])
                self.assertEqual(case["private"], entry["ownership"]["private"])
                self.assertEqual(case["local"], entry["local"])
                self.assertEqual(case["repeat"], entry["repeat"])
