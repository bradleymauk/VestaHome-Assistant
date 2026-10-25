"""Explicit independent checkpoint records and isolated durable CAS boundaries."""

import json
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.gateway_approvals import ApprovalError
from custom_components.vestahome.gateway_checkpoint import CheckpointRecord
from custom_components.vestahome.gateway_checkpoint_store import CheckpointStore
from custom_components.vestahome.gateway_identity import ExpectedCheckpoint
from tests.test_gateway_identity import empty, identity
from tests.test_gateway_ledger import paired


def checkpoint():
    return ExpectedCheckpoint.capture(identity(), empty())


class CheckpointModelTests(unittest.TestCase):
    def test_strict_roundtrip_and_private_repr(self):
        initial = CheckpointRecord(identity().origin, identity().coordinator)
        record = initial.advance(checkpoint())
        self.assertEqual(CheckpointRecord.decode(record.encode()), record)
        self.assertNotIn(identity().coordinator, repr(record))
        self.assertEqual(
            record.advance(ExpectedCheckpoint.capture(identity(), paired())).revision, 2
        )

    def test_rollback_same_generation_replacement_and_changed_history_are_not_advancement(self):
        initial = CheckpointRecord(identity().origin, identity().coordinator)
        record = initial.advance(checkpoint())
        for value in (
            checkpoint(),
            replace(checkpoint(), ledger_digest="a" * 64),
            replace(checkpoint(), ledger_generation=2),
            replace(checkpoint(), identity=replace(identity(), history="new-history", revision=2)),
            None,
        ):
            with self.assertRaises(ApprovalError):
                record.advance(value)
        with self.assertRaises(ApprovalError):
            initial.advance(ExpectedCheckpoint.capture(identity(), paired()))

    def test_malformed_documents_never_become_absence(self):
        value = json.loads(
            CheckpointRecord(identity().origin, identity().coordinator)
            .advance(checkpoint())
            .encode()
        )
        for document in (
            None,
            [],
            value | {"version": True},
            value | {"revision": True},
            value | {"revision": 0},
            value | {"checkpoint": None},
            value | {"extra": "private"},
            value | {"checkpoint": value["checkpoint"] | {"generation": True}},
            value | {"checkpoint": value["checkpoint"] | {"digest": "bad"}},
            value | {"checkpoint": value["checkpoint"] | {"extra": 1}},
        ):
            with self.assertRaises(ApprovalError):
                CheckpointRecord.decode(json.dumps(document))
        for payload in ('{"version":1,"version":1}', '{"x":NaN}', "[" * 10000, " " * 8193):
            with self.assertRaises(ApprovalError):
                CheckpointRecord.decode(payload)


class CheckpointStoreTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(
            self.enterContext(tempfile.TemporaryDirectory(prefix="vestahome-checkpoint-"))
        )
        self.store = self.make_store()

    def make_store(self, *, first_use=True, path=None):
        return CheckpointStore(
            path or self.root / "independent-checkpoint",
            identity().origin,
            identity().coordinator,
            first_use=first_use,
        )

    def save_initial(self):
        initial = self.store.load()
        return self.store.save(initial, initial.advance(checkpoint()))

    def test_read_creates_nothing_and_only_explicit_reviewed_save_creates_store(self):
        initial = self.store.load()
        self.assertIsNone(initial.checkpoint)
        self.assertFalse(self.store.directory.exists())
        saved = self.save_initial()
        self.assertEqual(self.make_store(first_use=False).load(), saved)

    def test_known_installation_never_regenerates_missing_state_after_restart(self):
        with self.assertRaises(ApprovalError):
            self.make_store(first_use=False).load()
        self.save_initial()
        self.store.path.unlink()
        with self.assertRaises(ApprovalError):
            self.store.load()
        with self.assertRaises(ApprovalError):
            self.make_store(first_use=False).load()

    def test_concurrent_stale_confirmation_cannot_replace_new_checkpoint(self):
        other = self.make_store()
        old = self.store.load()
        other_old = other.load()
        self.store.save(old, old.advance(checkpoint()))
        before = self.store.path.read_bytes()
        with self.assertRaises(ApprovalError):
            other.save(other_old, other_old.advance(checkpoint()))
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_corrupt_partial_and_foreign_files_are_preserved(self):
        self.store.directory.mkdir()
        self.store.path.write_bytes(b"synthetic-private-corrupt")
        before = self.store.path.read_bytes()
        with self.assertRaises(ApprovalError):
            self.store.load()
        self.assertEqual(self.store.path.read_bytes(), before)
        with self.assertRaises(ApprovalError):
            self.make_store(path=self.root / "relative" / "missing-child").load()

    def test_failed_and_lost_commit_require_reread_without_replay(self):
        old = self.store.load()
        proposed = old.advance(checkpoint())
        commit = self.store._commit

        def lost(connection):
            commit(connection)
            raise sqlite3.OperationalError("synthetic-private-failure")

        with patch.object(self.store, "_commit", side_effect=lost):
            with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
                self.store.save(old, proposed)
        with self.assertRaises(ApprovalError):
            self.store.save(old, proposed)
        self.assertEqual(self.store.load(), proposed)

    def test_separate_paths_and_explicit_first_use_decision_are_required(self):
        for path in (
            self.store.directory,
            self.store.directory.parent,
            self.store.directory / "child",
        ):
            with self.assertRaises(ApprovalError):
                self.store.require_separate_paths(path)
        self.store.require_separate_paths(self.root / "identity", self.root / "ledger")
        with self.assertRaises(ApprovalError):
            self.store.require_separate_paths("relative")
        with self.assertRaises(ApprovalError):
            self.make_store(first_use=None)
