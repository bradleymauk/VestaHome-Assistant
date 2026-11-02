"""Private identity lifecycle, exact restore fences and crash/CAS tests."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from custom_components.vestahome.gateway_approvals import MAX_REVISION, ApprovalError
from custom_components.vestahome.gateway_identity import CoordinatorIdentity, ExpectedCheckpoint
from custom_components.vestahome.gateway_identity_store import IdentityStore
from custom_components.vestahome.gateway_ledger import LedgerState
from tests.test_gateway_ledger import COORDINATOR, HISTORY, ORIGIN, paired


def identity():
    return CoordinatorIdentity(ORIGIN, COORDINATOR, HISTORY)


def empty(record=None):
    record = record or identity()
    return LedgerState(record.origin, record.coordinator, record.history)


class ModelTests(unittest.TestCase):
    def test_http_identity_and_checkpoint_keep_exact_local_origin(self):
        record = replace(identity(), origin="http://ha.local:8123/")
        self.assertEqual(CoordinatorIdentity.decode(record.encode()), record)
        checkpoint = ExpectedCheckpoint.capture(record, empty(record))
        self.assertEqual(checkpoint.identity.origin, record.origin)

    def test_identity_roundtrip_and_repr_redaction(self):
        record = identity()
        self.assertEqual(CoordinatorIdentity.decode(record.encode()), record)
        self.assertNotIn(COORDINATOR, repr(record))
        self.assertNotIn(COORDINATOR, repr(ExpectedCheckpoint.capture(record, empty())))

    def test_identity_strict_scalars_and_fields(self):
        value = json.loads(identity().encode())
        for document in (
            None,
            [],
            value | {"version": True},
            value | {"version": 2},
            value | {"revision": 0},
            value | {"revision": True},
            value | {"revision": MAX_REVISION + 1},
            value | {"origin": "http://8.8.8.8"},
            value | {"history": COORDINATOR},
            value | {"coordinator": "bad/id"},
            value | {"extra": "synthetic-private"},
        ):
            with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
                CoordinatorIdentity.decode(json.dumps(document))
        for payload in ('{"version":1,"version":1}', '{"x":NaN}', "[" * 10000, " " * 4097):
            with self.assertRaises(ApprovalError):
                CoordinatorIdentity.decode(payload)

    def test_checkpoint_matches_only_exact_identity_and_ledger_generation_digest(self):
        checkpoint = ExpectedCheckpoint.capture(identity(), paired())
        self.assertTrue(checkpoint.matches(identity(), paired()))
        for record, ledger in (
            (identity(), empty()),
            (replace(identity(), revision=2), paired()),
            (identity(), paired().retire("operation-a")),
            (identity(), paired(token="token-b")),
        ):
            self.assertFalse(checkpoint.matches(record, ledger))

    def test_checkpoint_requires_matching_root_coordinator_and_history(self):
        for change in (
            {"origin": "https://other.invalid"},
            {"coordinator": "other"},
            {"history": "other"},
        ):
            with self.assertRaises(ApprovalError):
                ExpectedCheckpoint.capture(replace(identity(), **change), empty())
        for generation, digest in (
            (True, "0" * 64),
            (-1, "0" * 64),
            (1, "A" * 64),
            (1, "short"),
            (MAX_REVISION + 1, "0" * 64),
        ):
            with self.assertRaises(ApprovalError):
                ExpectedCheckpoint(identity(), generation, digest)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vestahome-identity-test-")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "identity"
        self.store = IdentityStore(self.directory, ORIGIN)

    def initialize(self):
        self.assertIsNone(self.store.load())
        with patch(
            "custom_components.vestahome.gateway_identity_store._new_id",
            side_effect=(COORDINATOR, HISTORY),
        ):
            return self.store.initialize()

    def test_construction_and_missing_read_never_generate_or_write(self):
        with patch("custom_components.vestahome.gateway_identity_store._new_id") as generate:
            self.assertIsNone(self.store.load())
            self.assertIsNone(self.store.load())
            generate.assert_not_called()
        self.assertFalse(self.directory.exists())

    def test_explicit_initialize_and_restart_preserve_identity(self):
        with self.assertRaises(ApprovalError):
            self.store.initialize()
        record = self.initialize()
        self.assertEqual(record, identity())
        self.assertEqual(IdentityStore(self.directory, ORIGIN).load(), record)
        with self.assertRaises(ApprovalError):
            self.store.initialize()

    def test_partial_corrupt_and_missing_observed_store_never_regenerate(self):
        self.directory.mkdir()
        with self.assertRaises(ApprovalError):
            self.store.load()
        with self.assertRaises(ApprovalError):
            self.store.initialize()
        self.store.path.write_bytes(b"synthetic private corrupt store")
        with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
            self.store.load()
        self.store.path.unlink()
        self.directory.rmdir()
        with self.assertRaises(ApprovalError):
            self.store.load()

    def test_root_rebinding_and_foreign_header_are_refused_before_open(self):
        self.initialize()
        with self.assertRaises(ApprovalError):
            IdentityStore(self.directory, "https://other.invalid").load()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("PRAGMA application_id=1")
        with patch.object(self.store, "_connect") as connect:
            with self.assertRaises(ApprovalError):
                self.store.load()
            connect.assert_not_called()

    def test_rotation_changes_history_not_coordinator_and_stale_cas_denies(self):
        first = self.initialize()
        other = IdentityStore(self.directory, ORIGIN)
        other.load()
        rotated = self.store.rotate_history(first)
        self.assertEqual(rotated.coordinator, first.coordinator)
        self.assertNotEqual(rotated.history, first.history)
        self.assertEqual(rotated.revision, 2)
        with self.assertRaises(ApprovalError):
            other.rotate_history(first)
        self.assertEqual(other.load(), rotated)
        with self.assertRaises(ApprovalError):
            other.save(rotated, replace(rotated, coordinator="rebound", history="new", revision=3))
        with self.assertRaises(ApprovalError):
            other.save(rotated, replace(rotated, revision=3))

    def test_initialization_race_never_overwrites_another_identity(self):
        stores = [IdentityStore(self.directory, ORIGIN), IdentityStore(self.directory, ORIGIN)]
        for store in stores:
            store.load()
        barrier = Barrier(2, timeout=5)

        def initialize(store):
            barrier.wait()
            try:
                return store.initialize()
            except ApprovalError:
                return None

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(initialize, stores))
        winners = [record for record in results if record is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual(IdentityStore(self.directory, ORIGIN).load(), winners[0])

    def test_rotation_failure_before_and_after_commit_requires_reload(self):
        first = self.initialize()
        proposed = replace(first, history="new-history", revision=2)
        original = self.store._commit
        for phase in ("before", "after"):

            def fail(connection, phase=phase):
                if phase == "after":
                    original(connection)
                raise OSError("synthetic-private")

            with patch.object(self.store, "_commit", side_effect=fail):
                with self.assertRaises(ApprovalError):
                    self.store.save(first, proposed)
            with self.assertRaises(ApprovalError):
                self.store.save(first, proposed)
            self.assertEqual(self.store.load(), first if phase == "before" else proposed)

    def test_partial_first_commit_remains_unavailable_and_does_not_generate_again(self):
        self.store.load()
        with patch.object(self.store, "_commit", side_effect=OSError("synthetic-private")):
            with self.assertRaises(ApprovalError):
                self.store.initialize()
        self.assertTrue(self.store.path.exists())
        with patch("custom_components.vestahome.gateway_identity_store._new_id") as generate:
            with self.assertRaises(ApprovalError):
                self.store.load()
            with self.assertRaises(ApprovalError):
                self.store.initialize()
            generate.assert_not_called()

    def test_observed_rollback_and_same_generation_replacement_are_rejected(self):
        first = self.initialize()
        before = self.store.path.read_bytes()
        self.store.rotate_history(first)
        self.store.path.write_bytes(before)
        with self.assertRaises(ApprovalError):
            self.store.load()

    def test_identity_calls_refuse_event_loop(self):
        with patch(
            "custom_components.vestahome.gateway_approval_store.asyncio.get_running_loop",
            return_value=object(),
        ):
            for call in (
                self.store.load,
                self.store.initialize,
                lambda: self.store.rotate_history(identity()),
            ):
                with self.assertRaises(ApprovalError):
                    call()
        self.assertFalse(self.directory.exists())

    def test_process_exit_before_after_rotation_commit_preserves_one_identity(self):
        self.initialize()
        source = """
import os, sys
def deny(event, arguments):
    if event.startswith('socket.'):
        raise PermissionError('No network in identity crash tests')
sys.addaudithook(deny)
from custom_components.vestahome.gateway_identity_store import IdentityStore
from tests.test_gateway_identity import ORIGIN
store = IdentityStore(sys.argv[1], ORIGIN)
state = store.load()
original = store._commit
def crash(connection):
    if sys.argv[2] == 'after':
        original(connection)
    os._exit(73)
store._commit = crash
store.rotate_history(state)
"""
        for phase in ("before", "after"):
            result = subprocess.run(
                [sys.executable, "-B", "-W", "error", "-c", source, str(self.directory), phase],
                cwd=Path(__file__).parents[1],
                env={
                    key: os.environ[key]
                    for key in ("SystemRoot", "WINDIR", "TEMP", "TMP")
                    if key in os.environ
                },
                capture_output=True,
                timeout=10,
                check=False,
            )
            self.assertEqual(result.returncode, 73, result.stderr)
            reopened = IdentityStore(self.directory, ORIGIN).load()
            self.assertEqual(reopened.coordinator, COORDINATOR)
            self.assertEqual(reopened.revision, 1 if phase == "before" else 2)
            self.assertEqual(reopened.history == HISTORY, phase == "before")
