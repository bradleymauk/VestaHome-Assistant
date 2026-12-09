"""Exact reviewed History deletion, durable reconciliation and explicit upgrade."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from test_history_repository import capture

from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_repository import (
    APPLICATION_ID,
    SCHEMA_V1,
    HistoryRepository,
)
from custom_components.vestahome.history_wire import dispatch


class HistoryDeletionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="vestahome-history-delete-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "history.sqlite3"
        self.store = HistoryRepository(self.path)
        self.state = self.store.create()
        self.records = []

    def append(self):
        record = capture(len(self.records))
        self.state = self.store.append(record, PublishStatus.ACKNOWLEDGED, self.state.revision)
        self.records.append(record)
        return record.summary.identity

    def delete(self, identities, operation=None, revision=None):
        result = self.store.delete(
            self.state.store_id,
            self.state.revision if revision is None else revision,
            operation or str(uuid4()),
            tuple(identities),
        )
        self.state = result[0]
        return result

    def legacy(self):
        self.path.unlink()
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            for statement in SCHEMA_V1:
                connection.execute(statement)
            connection.execute("INSERT INTO state VALUES(1,?,0)", (str(uuid4()),))
            connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
            connection.execute("PRAGMA user_version=1")
        self.store = HistoryRepository(self.path)
        self.state = self.store.validate_startup()

    def test_exact_bulk_deletion_is_atomic_and_preserves_other_boards(self):
        ids = [self.append() for _ in range(4)]
        result = self.delete([ids[0], ids[2]])
        self.assertEqual((result[1], result[2]), (5, 2))
        self.assertEqual([s.identity for s in self.store.list_metadata()[1]], [ids[3], ids[1]])
        self.assertEqual(self.store.get(ids[1], 5), self.records[1])
        reopened = HistoryRepository(self.path)
        self.assertEqual(reopened.validate_startup(), self.state)
        with self.assertRaisesRegex(HistoryError, "stale_history"):
            self.store.append(self.records[0], PublishStatus.ACKNOWLEDGED, 0)

    def test_invalid_or_partly_missing_selection_never_partially_deletes(self):
        item = self.append()
        before = self.store.list_metadata()
        for identities in [(), (item, item), (item, str(uuid4())), ("invalid",)]:
            with self.subTest(identities=identities), self.assertRaises(HistoryError):
                self.delete(identities)
            self.assertEqual(self.store.list_metadata(), before)
        with self.assertRaisesRegex(HistoryError, "stale_history"):
            self.delete([item], revision=0)
        with self.assertRaisesRegex(HistoryError, "history_store_changed"):
            self.store.delete(str(uuid4()), 1, str(uuid4()), (item,))
        self.assertEqual(self.store.list_metadata(), before)

    def test_precommit_failure_rolls_back_rows_hash_revision_and_receipt(self):
        item = self.append()
        before = self.store.list_metadata()
        operation = str(uuid4())
        with patch.object(self.store, "_before_commit", side_effect=OSError("private")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.delete([item], operation)
        self.assertEqual(self.store.list_metadata(), before)
        self.assertEqual(self.delete([item], operation)[1:], (2, 1))

    def test_native_delete_checks_commit_authority_but_original_lookup_does_not_claim_it(self):
        item = self.append()
        before = self.store.list_metadata()
        command = {
            "op": "delete",
            "store_id": self.state.store_id,
            "revision": str(self.state.revision),
            "operation_id": str(uuid4()),
            "identities": [item],
            "confirm": True,
        }

        def revoked():
            raise HistoryError("unauthorized")

        with self.assertRaisesRegex(HistoryError, "unauthorized"):
            dispatch(self.store, json.dumps(command), before_commit=revoked)
        self.assertEqual(self.store.list_metadata(), before)
        committed = json.loads(dispatch(self.store, json.dumps(command)))
        found = json.loads(
            dispatch(
                self.store, json.dumps(command | {"original_only": True}), before_commit=revoked
            )
        )
        self.assertEqual(found["deletion"], committed["deletion"])

    def test_lost_reply_exact_receipt_replay_does_not_delete_later_items(self):
        first = self.append()
        operation = str(uuid4())
        with patch.object(self.store, "_after_commit", side_effect=OSError("private")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.delete([first], operation)
        self.state = self.store.list_metadata()[0]
        later = self.append()
        replay = self.delete([first], operation, revision=1)
        self.assertEqual((replay[0].revision, replay[1], replay[2]), (3, 2, 1))
        self.assertEqual([s.identity for s in self.store.list_metadata()[1]], [later])
        with self.assertRaisesRegex(HistoryError, "history_operation_reused"):
            self.delete([later], operation)

    def test_retention_counts_rows_not_revision_gaps_and_receipts_are_bounded(self):
        ids = [self.append() for _ in range(30)]
        self.delete(ids[:-1])
        self.append()
        self.assertEqual(len(self.store.list_metadata()[1]), 2)
        first_request = None
        for index in range(31):
            item = self.append()
            operation, revision = str(uuid4()), self.state.revision
            if index == 0:
                first_request = operation, revision, item
            self.delete([item], operation)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM deletions").fetchone(), (30,))
        operation, revision, item = first_request
        with self.assertRaisesRegex(HistoryError, "stale_history"):
            self.delete([item], operation, revision)
        for _ in range(35):
            self.append()
        self.assertEqual(len(self.store.list_metadata()[1]), 30)

    def test_tampered_missing_rows_receipts_or_revision_fail_unchanged_admission(self):
        item = self.append()
        self.delete([item])
        for sql in ["DELETE FROM deletions", "UPDATE state SET revision=revision+1"]:
            original = self.path.read_bytes()
            with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
                connection.execute(sql)
            corrupted = self.path.read_bytes()
            with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
                HistoryRepository(self.path).validate_startup()
            self.assertEqual(self.path.read_bytes(), corrupted)
            self.path.write_bytes(original)
        self.append()
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("DELETE FROM entries")
        with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
            HistoryRepository(self.path).validate_startup()

    def test_legacy_startup_never_migrates_and_explicit_upgrade_preserves_records(self):
        self.legacy()
        item = self.append()
        before = self.path.read_bytes()
        self.assertEqual(HistoryRepository(self.path).validate_startup().schema_version, 1)
        self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaisesRegex(HistoryError, "history_upgrade_required"):
            self.delete([item])
        upgraded = self.store.upgrade(self.state.store_id, self.state.revision)
        self.assertEqual(
            (upgraded.store_id, upgraded.revision, upgraded.schema_version),
            (self.state.store_id, 2, 3),
        )
        self.assertEqual(self.store.get(item, 2), self.records[0])
        self.assertEqual(self.store.upgrade(upgraded.store_id, 1), upgraded)
        self.state = upgraded
        self.delete([item])

    def test_upgrade_rollback_and_stale_fences_preserve_legacy_format(self):
        self.legacy()
        self.append()
        before = self.store.list_metadata()
        with self.assertRaisesRegex(HistoryError, "stale_history"):
            self.store.upgrade(self.state.store_id, 0)
        with patch.object(self.store, "_before_commit", side_effect=OSError("private")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.store.upgrade(self.state.store_id, 1)
        self.assertEqual(self.store.list_metadata(), before)
        self.assertEqual(HistoryRepository(self.path).validate_startup().schema_version, 1)

    def test_wire_requires_exact_confirmed_shapes_and_returns_original_receipt(self):
        item = self.append()
        request = {
            "op": "delete",
            "store_id": self.state.store_id,
            "revision": "1",
            "operation_id": str(uuid4()),
            "identities": [item],
            "confirm": True,
        }
        for change in [
            {"confirm": 1},
            {"confirm": False},
            {"revision": 1},
            {"identities": [item, item]},
            {"original_only": 1},
            {"original_only": False},
            {"extra": True},
        ]:
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(HistoryError, "invalid_history_request"),
            ):
                dispatch(self.store, json.dumps(request | change))
        lookup = json.dumps(request | {"original_only": True})
        before = self.store.list_metadata()
        with self.assertRaisesRegex(HistoryError, "history_original_missing"):
            dispatch(self.store, lookup)
        self.assertEqual(self.store.list_metadata(), before)
        result = json.loads(dispatch(self.store, json.dumps(request)))
        self.assertEqual(result["schema_version"], 3)
        self.assertEqual(result["entries"], [])
        self.assertEqual(
            result["deletion"],
            {"operation_id": request["operation_id"], "revision": "2", "deleted_count": 1},
        )
        with patch.object(self.store, "_before_commit", side_effect=OSError("unexpected write")):
            self.assertEqual(json.loads(dispatch(self.store, lookup)), result)
