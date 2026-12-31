"""Explicit-path History candidate: no HA, live publish, Library or user data."""

import asyncio
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from custom_components.vestahome.domain.history import (
    HISTORY_LIMIT,
    HistoryError,
    HistoryRecord,
    HistorySummary,
)
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.history_wire import dispatch


def capture(index=0, *, source="physical"):
    message = LogicalMessage([["A" if index % 2 else "Blank"] * 22 for _ in range(6)])
    published = datetime(2026, 10, 18, 10, tzinfo=UTC) + timedelta(seconds=index)
    return HistoryRecord(
        HistorySummary(
            str(uuid4()),
            "synthetic_target",
            "Private synthetic target",
            source,
            published.isoformat().replace("+00:00", "Z"),
        ),
        message,
    )


class HistoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="vestahome-history-test-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "publication.sqlite3"
        self.store = HistoryRepository(self.path)
        self.initial = self.store.create()

    def append(self, record, revision=0):
        return self.store.append(record, PublishStatus.ACKNOWLEDGED, revision)

    def sql(self, statement):
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute(statement)

    def read_once(self, request, attribution=None):
        statements = []
        connect = self.store._connect

        def traced(*, readonly):
            connection = connect(readonly=readonly)
            connection.set_trace_callback(statements.append)
            return connection

        with patch.object(self.store, "_connect", side_effect=traced) as opens:
            result = json.loads(dispatch(self.store, json.dumps(request), attribution))
        opens.assert_called_once_with(readonly=True)
        reads = [sql.lower() for sql in statements if "from entries" in sql.lower()]
        self.assertEqual(len(reads), 2 if request["op"] == "get" else 1)
        self.assertEqual(1, sum("FROM owned_merge_origins" in sql for sql in statements))
        self.assertLessEqual(sum("FROM rotation_history_hidden" in sql for sql in statements), 1)
        self.assertEqual(1, reads[0].count("payload"))
        self.assertIn("substr(payload,1,", reads[0])
        self.assertIn(f"limit {HISTORY_LIMIT + 1}", reads[0])
        return result

    def test_empty_list_skips_attribution_and_every_read_rechecks_integrity(self):
        stamps = Mock()
        self.assertEqual(self.read_once({"op": "list"}, stamps)["entries"], [])
        stamps.snapshot.assert_not_called()
        self.append(capture())
        self.assertEqual(len(self.read_once({"op": "list"})["entries"]), 1)
        self.sql("UPDATE entries SET target_name='Changed synthetic target'")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
            self.read_once({"op": "list"})
        self.assertEqual(before, self.path.read_bytes())

    def test_confirmed_capture_reopens_exactly_and_metadata_has_no_payload(self):
        record = capture()
        saved = self.append(record)
        self.assertEqual((saved.store_id, saved.revision), (self.initial.store_id, 1))
        state, summaries = self.store.list_metadata()
        self.assertEqual((state, summaries), (saved, (record.summary,)))
        self.assertFalse(hasattr(summaries[0], "message"))
        self.assertEqual(self.store.get(record.summary.identity, state.revision), record)
        reopened = HistoryRepository(self.path)
        with self.assertRaisesRegex(HistoryError, "history_not_admitted"):
            reopened.list_metadata()
        self.assertEqual(reopened.validate_startup(), saved)
        self.assertEqual(reopened.get(record.summary.identity, 1), record)
        self.assertNotIn(record.summary.target_name, repr(record))
        self.assertNotIn(record.summary.target_name, repr(summaries[0]))

    def test_physical_note_capture_preserves_product_and_target_after_reopen(self):
        from custom_components.vestahome.domain.history_identity import history_key
        from custom_components.vestahome.domain.message import NoteMessage

        flagship = capture()
        note = HistoryRecord(replace(capture(1).summary, product="Note"), NoteMessage.blank())
        self.append(flagship)
        saved = self.append(note, 1)
        self.store = HistoryRepository(self.path)
        self.assertEqual(self.store.validate_startup(), saved)
        page = self.read_once({"op": "list"})
        self.assertEqual(self.store.list_metadata(), (saved, (note.summary, flagship.summary)))
        for row, record in zip(page["entries"], (note, flagship), strict=True):
            self.assertEqual(row["id"], record.summary.identity)
            self.assertNotIn("message", row)
            point = dict(op="get", store_id=saved.store_id, revision="2", identity=row["id"])
            self.assertEqual(
                self.read_once(point)["record"], row | {"message": record.message.to_data()}
            )
            for change in (dict(revision="1"), dict(store_id=str(uuid4()))):
                with self.assertRaisesRegex(HistoryError, "stale_history"):
                    self.read_once(point | change)
            key = history_key("board", row["id"])
            self.sql(f"INSERT INTO rotation_history_hidden VALUES('{key}')")
            with self.assertRaisesRegex(HistoryError, "history_missing"):
                self.read_once(point)
            self.assertEqual(self.store.get(row["id"], saved.revision), record)
        self.assertEqual(self.read_once({"op": "list"})["entries"], [])

    def test_failed_uncertain_cancelled_observed_or_untyped_outcomes_never_append(self):
        record = capture()
        for status in [
            *filter(lambda s: s != PublishStatus.ACKNOWLEDGED, PublishStatus),
            "acknowledged",
            "observed",
            True,
            None,
        ]:
            with self.subTest(status=status):
                with self.assertRaisesRegex(HistoryError, "unconfirmed_history"):
                    self.store.append(record, status, 0)
        self.assertEqual(self.store.list_metadata(), (self.initial, ()))

    def test_virtual_and_physical_are_distinct_and_passive_reads_do_not_append(self):
        physical, virtual = capture(), capture(1, source="playground")
        self.append(physical)
        self.append(virtual, 1)
        for _ in range(3):
            state, summaries = self.store.list_metadata()
            self.assertEqual(tuple(row.source for row in summaries), ("playground", "physical"))
            self.assertEqual(self.store.get(virtual.summary.identity, state.revision), virtual)
        self.assertEqual(state.revision, 2)

    def test_retention_is_thirty_global_entries_and_stale_evicted_retry_cannot_resurrect(self):
        records = [capture(index) for index in range(HISTORY_LIMIT + 5)]
        for revision, record in enumerate(records):
            self.append(record, revision)
        state, summaries = self.store.list_metadata()
        self.assertEqual(summaries, tuple(r.summary for r in reversed(records[-HISTORY_LIMIT:])))
        with self.assertRaisesRegex(HistoryError, "stale_history"):
            self.append(records[0], 0)
        with self.assertRaisesRegex(HistoryError, "history_missing"):
            self.store.get(records[0].summary.identity, state.revision)
        self.assertEqual(self.store.list_metadata(), (state, summaries))

    def test_retained_replay_requires_exact_original_capture_and_revision(self):
        first, second = capture(), capture(1)
        self.append(first)
        state = self.append(second, 1)
        self.assertEqual(self.append(first), state)
        for record, revision in ((replace(first, message=second.message), 0), (first, 1)):
            with self.assertRaisesRegex(HistoryError, "history_identity_reused"):
                self.append(record, revision)
        self.assertEqual(self.store.list_metadata()[0], state)

    def test_stale_point_read_and_stale_writer_fail_without_mutation(self):
        first = capture()
        self.append(first)
        with self.assertRaisesRegex(HistoryError, "stale_history"):
            self.store.get(first.summary.identity, 0)
        with self.assertRaisesRegex(HistoryError, "stale_history"):
            self.append(capture(1), 0)
        self.assertEqual(self.store.list_metadata()[0].revision, 1)

    def test_failed_commit_rolls_back_insert_prune_and_revision_together(self):
        for revision in range(HISTORY_LIMIT):
            self.append(capture(revision), revision)
        previous = self.store.list_metadata()
        record = capture(1)
        with patch.object(self.store, "_before_commit", side_effect=OSError("private path")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.append(record, HISTORY_LIMIT)
        self.assertEqual(self.store.list_metadata(), previous)
        self.assertEqual(self.append(record, HISTORY_LIMIT).revision, HISTORY_LIMIT + 1)

    def test_lost_commit_reply_replay_never_appends_twice(self):
        record = capture()
        with patch.object(self.store, "_after_commit", side_effect=OSError("private path")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.append(record)
        self.assertEqual(self.append(record).revision, 1)
        self.assertEqual(self.store.list_metadata()[1], (record.summary,))

    def test_future_schema_preserved_without_reset(self):
        self.sql("PRAGMA user_version=999")
        original = self.path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "unsupported_history_schema"):
            self.store.validate_startup()
        self.assertEqual(self.path.read_bytes(), original)
        with self.assertRaisesRegex(HistoryError, "history_not_admitted"):
            self.store.list_metadata()

    def test_foreign_missing_and_empty_files_are_never_initialized_by_admission(self):
        for name, content in (
            ("foreign", b"private invalid database"),
            ("empty", b""),
            ("missing", None),
        ):
            path = self.path.with_name(name)
            if content is not None:
                path.write_bytes(content)
            with self.assertRaises(HistoryError):
                HistoryRepository(path).validate_startup()
            self.assertEqual(path.read_bytes() if path.exists() else None, content)
        original = self.path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "history_unavailable"):
            self.store.create()
        self.assertEqual(self.path.read_bytes(), original)

    def test_startup_rejects_corrupt_logical_payload_without_exposing_content(self):
        self.append(capture())
        self.sql("UPDATE entries SET payload='private invalid logical board'")
        original = self.path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "invalid_history_store") as failure:
            self.store.validate_startup()
        self.assertNotIn("private invalid", str(failure.exception))
        self.assertEqual(self.path.read_bytes(), original)

    def test_startup_rejects_gaps_or_extra_schema_without_repair(self):
        self.append(capture())
        for statement in (
            "UPDATE state SET revision=2",
            "CREATE TABLE foreign_records (id INTEGER)",
        ):
            with self.subTest(statement=statement):
                self.sql(statement)
                original = self.path.read_bytes()
                with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
                    self.store.validate_startup()
                self.assertEqual(self.path.read_bytes(), original)

    def test_oversized_corrupt_fields_are_rejected_at_bounded_reads(self):
        self.append(capture())
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("PRAGMA ignore_check_constraints=ON")
            connection.execute("UPDATE entries SET payload=?", ("X" * 100_000,))
        with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
            self.store.validate_startup()

    def test_exclusive_lock_fails_boundedly_and_releases_for_explicit_retry(self):
        record = capture()
        with closing(sqlite3.connect(self.path, autocommit=True)) as blocker:
            blocker.execute("BEGIN EXCLUSIVE")
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.append(record)
            blocker.execute("ROLLBACK")
        self.assertEqual(self.append(record).revision, 1)

    def test_replaced_store_cannot_be_silently_adopted_by_existing_owner(self):
        other_path = self.path.with_name("other.sqlite3")
        other = HistoryRepository(other_path)
        other.create()
        self.path.write_bytes(other_path.read_bytes())
        with self.assertRaisesRegex(HistoryError, "history_store_changed"):
            self.append(capture())

    def test_domain_rejects_invalid_identity_target_label_time_source_and_message(self):
        record = capture()
        for changes in (
            {"identity": "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA"},
            {"identity": "X" * 10_000},
            {"target_id": "http://private"},
            {"target_name": " "},
            {"target_name": "A" * 81},
            {"target_name": "A" * 10_000},
            {"target_name": "\ud800"},
            {"target_name": "private\nvalue"},
            {"published_utc": "2026-10-18T10:00:00"},
            {"source": "preview"},
        ):
            with self.subTest(changes=changes):
                with self.assertRaisesRegex(HistoryError, "invalid_history_record"):
                    replace(record.summary, **changes)
        with self.assertRaises(HistoryError):
            replace(record, message="native codes are not messages")
        with self.assertRaises(HistoryError):
            self.store.append(record, PublishStatus.ACKNOWLEDGED, True)

    def test_calls_on_event_loop_fail_before_any_file_work(self):
        # Match the existing Library guard test: no loop/self-pipe/socket is needed.
        with patch.object(asyncio, "get_running_loop", return_value=object()):
            with self.assertRaisesRegex(HistoryError, "blocking_history_call"):
                self.store.list_metadata()
