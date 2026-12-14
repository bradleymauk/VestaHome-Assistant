"""Offline ledger atomicity and original-principal lookup; disposable files only."""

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

from custom_components.vestahome.gateway_approval_store import ApprovalStore
from custom_components.vestahome.gateway_approvals import MAX_REVISION, ApprovalError
from custom_components.vestahome.gateway_ledger import LedgerState
from custom_components.vestahome.gateway_ledger_store import LedgerStore
from custom_components.vestahome.gateway_pairing_json import PairingDocument
from custom_components.vestahome.gateway_reconciliation import (
    ReconciliationDocument,
    matches_commit,
)
from tests.test_gateway_approvals import COORDINATOR, ORIGIN

HISTORY = "history-a"


def initial():
    return LedgerState(ORIGIN, COORDINATOR, HISTORY)


def review(state=None, *, operation="pair", client="client-a", epoch="0"):
    state = state or initial()
    return PairingDocument(
        "review",
        operation,
        COORDINATOR,
        client,
        "original-challenge",
        epoch,
        str(state.approvals.revision),
        "review-a",
        ("content",),
        ("board-a",),
        None,
    )


def paired(state=None, operation_id="operation-a", token="token-a", client="client-a"):
    state = state or initial()
    return state.commit(operation_id, "user-a", token, review(state, client=client))


def unpaired(state):
    return state.commit(
        "operation-b", "user-a", "token-a", review(state, operation="unpair", epoch="1")
    )


def query(operation_id="operation-a"):
    return ReconciliationDocument(
        "reconcile-request",
        COORDINATOR,
        HISTORY,
        "client-a",
        "fresh-challenge",
        operation_id,
        None,
        None,
        None,
        None,
    )


class ModelTests(unittest.TestCase):
    def test_roundtrip_pair_unpair_and_retirement(self):
        state = paired()
        response = state.lookup("user-a", "token-a", query())
        self.assertTrue(matches_commit(query(), review(), response))
        self.assertEqual(response.revision, "1")
        state = unpaired(state)
        self.assertEqual(state.approvals.rows, ())
        self.assertEqual(state.lookup("user-a", "token-a", query("operation-b")).result.epoch, "1")
        self.assertEqual(LedgerState.decode(state.encode()), state)
        retired = state.retire("operation-b")
        self.assertEqual(retired.approvals, state.approvals)
        self.assertEqual(retired.revision, 3)
        response = retired.lookup("user-a", "token-a", query("operation-b"))
        self.assertEqual(
            (response.status, response.review, response.result, response.revision),
            ("expired", None, None, None),
        )
        self.assertEqual(LedgerState.decode(retired.encode()), retired)

    def test_lookup_does_not_disclose_other_principal_or_client(self):
        state = unpaired(paired())
        for current in (state, state.retire("operation-b")):
            for user, token, request in (
                ("user-b", "token-a", query("operation-b")),
                ("user-a", "token-b", query("operation-b")),
                ("user-a", "token-a", replace(query("operation-b"), client="client-b")),
                ("user-a", "token-a", query("missing")),
            ):
                result = current.lookup(user, token, request)
                self.assertEqual(
                    (result.status, result.revision, result.review, result.result),
                    ("unknown", None, None, None),
                )

    def test_changed_installation_or_history_is_failure_not_unknown(self):
        for change in (
            {"coordinator": "other"},
            {"history": "other"},
            {"status": "unknown"},
            {"challenge": "invalid/challenge"},
            {"kind": "reconcile-result"},
        ):
            with self.assertRaises(ApprovalError):
                paired().lookup("user-a", "token-a", replace(query(), **change))

    def test_duplicate_and_retired_operation_id_never_reexecute(self):
        state = unpaired(paired())
        for current in (state, state.retire("operation-a")):
            for token, client in (("token-a", "client-a"), ("token-b", "client-b")):
                with self.assertRaises(ApprovalError):
                    paired(current, token=token, client=client)

    def test_unpair_requires_exact_original_principal_epoch_and_grants(self):
        state = paired()
        original = review(state, operation="unpair", epoch="1")
        for user, token, document in (
            ("user-b", "token-a", original),
            ("user-a", "token-b", original),
            ("user-a", "token-a", replace(original, scopes=("credential",))),
            ("user-a", "token-a", replace(original, boards=())),
            ("user-a", "token-a", replace(original, epoch="0")),
        ):
            with self.assertRaises(ApprovalError):
                state.commit("operation-b", user, token, document)
        self.assertEqual(state.approvals.rows[0].epoch, 1)

    def test_stale_base_resume_and_unvalidated_review_rejected(self):
        state = paired()
        for document in (
            review(),
            review(state, operation="resume", epoch="1"),
            replace(review(state), kind="request"),
            replace(review(state), coordinator="other"),
            replace(review(state), boards=("invalid/board",)),
            replace(review(state), scopes=None),
            None,
        ):
            with self.assertRaises(ApprovalError):
                state.commit("operation-b", "user-b", "token-b", document)

    def test_budgets_never_evict_or_reuse_markers(self):
        state = paired().retire("operation-a")
        with patch("custom_components.vestahome.gateway_ledger.MAX_OPERATIONS", 1):
            with self.assertRaises(ApprovalError):
                paired(state, "operation-b", "token-b", "client-b")
        with patch("custom_components.vestahome.gateway_ledger.MAX_BYTES", 1):
            with self.assertRaises(ApprovalError):
                state.encode()
        with self.assertRaises(ApprovalError):
            replace(state, revision=MAX_REVISION).retire("operation-a")

    def test_corrupt_or_v1_documents_never_become_ledger(self):
        value = json.loads(paired().encode())
        for payload in (
            "null",
            "[]",
            '{"version":2,"version":2}',
            initial().approvals.encode(),
            json.dumps(value | {"version": True}),
            json.dumps(value | {"extra": "private"}),
            json.dumps(value | {"history": "bad/history"}),
            json.dumps(value | {"generation": False}),
            json.dumps(value | {"receipts": []}),
            json.dumps(value | {"receipts": value["receipts"] * 2}),
        ):
            with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
                LedgerState.decode(payload)

    def test_malformed_receipt_and_missing_half_never_decode_as_retired(self):
        value = json.loads(paired().encode())
        row = value["receipts"][0]
        for change in (
            {"review": None},
            {"result": None},
            {"result": {}},
            {"review": {}},
            {"revision": True},
            {"revision": 2},
            {"extra": "private"},
            {"user": "bad/user"},
            {"result": row["result"] | {"epoch": "2"}},
        ):
            with self.assertRaises(ApprovalError):
                LedgerState.decode(json.dumps(value | {"receipts": [row | change]}))

    def test_generation_exhaustion_and_redacted_repr(self):
        state = replace(paired(), revision=MAX_REVISION)
        with self.assertRaises(ApprovalError):
            unpaired(state)
        with self.assertRaises(ApprovalError):
            state.retire("operation-a")
        for value in (state, state.receipts[0], state.receipts[0].review):
            self.assertNotIn("token-a", repr(value))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vestahome-ledger-test-")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "ledger"
        self.store = self.open_store()

    def open_store(self, **changes):
        return LedgerStore(
            self.directory,
            changes.get("origin", ORIGIN),
            changes.get("coordinator", COORDINATOR),
            changes.get("history", HISTORY),
        )

    def save_first(self):
        self.assertEqual(self.store.load(), initial())
        return self.store.save(initial(), paired())

    def test_explicit_first_use_and_restart_commit_approval_with_receipt(self):
        self.assertFalse(self.directory.exists())
        self.store.load()
        self.assertFalse(self.directory.exists())
        state = self.save_first()
        self.assertEqual(self.open_store().load(), state)
        state = self.store.save(state, unpaired(state))
        reopened = self.open_store().load()
        self.assertEqual(reopened.approvals.rows, ())
        self.assertEqual(
            reopened.lookup("user-a", "token-a", query("operation-b")).status, "committed"
        )

    def test_context_mismatch_and_v1_store_fail_closed_without_migration(self):
        self.save_first()
        for change in (
            {"history": "other"},
            {"coordinator": "other"},
            {"origin": "https://other.invalid"},
        ):
            with self.assertRaises(ApprovalError):
                self.open_store(**change).load()
        old = ApprovalStore(Path(self.temporary.name) / "v1", ORIGIN, COORDINATOR)
        empty = old.load()
        old.save(empty, paired().approvals)
        before = old.path.read_bytes()
        with self.assertRaises(ApprovalError):
            LedgerStore(old.directory, ORIGIN, COORDINATOR, HISTORY).load()
        self.assertEqual(old.path.read_bytes(), before)

    def test_stale_and_forged_generations_never_partially_write(self):
        state = self.save_first()
        other = self.open_store()
        other.load()
        committed = self.store.save(state, unpaired(state))
        for proposed in (
            paired(state, "operation-c", "token-b", "client-b"),
            state.retire("operation-a"),
        ):
            with self.assertRaises(ApprovalError):
                other.save(state, proposed)
        other.load()
        forged = replace(committed, revision=committed.revision + 1, history="other")
        with self.assertRaises(ApprovalError):
            other.save(committed, forged)
        self.assertEqual(other.load(), committed)

    def test_concurrent_cas_commits_exactly_one_whole_mutation(self):
        state = self.save_first()
        stores = [self.open_store(), self.open_store()]
        for store in stores:
            store.load()
        barrier = Barrier(2, timeout=5)

        def save(index):
            barrier.wait()
            try:
                return stores[index].save(
                    state, paired(state, f"operation-{index}", f"token-{index}", f"client-{index}")
                )
            except ApprovalError:
                return None

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(save, range(2)))
        winners = [result for result in results if result is not None]
        self.assertEqual(len(winners), 1)
        self.assertEqual(self.open_store().load(), winners[0])

    def test_precommit_failure_and_postcommit_uncertainty_require_reload(self):
        state = self.save_first()
        proposed = unpaired(state)
        original = self.store._commit
        for phase in ("before", "after"):

            def fail(connection, phase=phase):
                if phase == "after":
                    original(connection)
                raise OSError("synthetic-private")

            with patch.object(self.store, "_commit", side_effect=fail):
                with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
                    self.store.save(state, proposed)
            with self.assertRaises(ApprovalError):
                self.store.save(state, proposed)
            self.assertEqual(self.store.load(), state if phase == "before" else proposed)

    def test_retirement_and_rollback_preserve_high_water(self):
        state = self.save_first()
        before = self.store.path.read_bytes()
        retired = self.store.save(state, state.retire("operation-a"))
        self.assertEqual(self.open_store().load(), retired)
        self.store.path.write_bytes(before)
        with self.assertRaises(ApprovalError):
            self.store.load()

    def test_missing_foreign_and_corrupt_files_are_not_unknown_receipts(self):
        self.save_first()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("UPDATE approvals SET digest='corrupt'")
        with self.assertRaises(ApprovalError):
            self.store.load()

    def test_failed_first_initialization_never_becomes_empty_success(self):
        self.store.load()
        with patch.object(self.store, "_commit", side_effect=OSError("synthetic-private")):
            with self.assertRaises(ApprovalError):
                self.store.save(initial(), paired())
        self.assertTrue(self.store.path.exists())
        with self.assertRaises(ApprovalError):
            self.open_store().load()

    def test_forged_receipt_or_registry_cannot_bypass_transition_validation(self):
        state = self.save_first()
        proposed = unpaired(state)
        for forged in (
            replace(proposed, approvals=replace(proposed.approvals, rows=state.approvals.rows)),
            replace(
                proposed,
                receipts=(replace(proposed.receipts[0], user="other"), proposed.receipts[1]),
            ),
        ):
            with self.assertRaises(ApprovalError):
                self.store.save(state, forged)
        self.assertEqual(self.open_store().load(), state)

    def test_foreign_schema_is_rejected_before_sqlite_recovery_open(self):
        self.save_first()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute("PRAGMA user_version=2")
        with patch.object(self.store, "_connect") as connect:
            with self.assertRaises(ApprovalError):
                self.store.load()
            connect.assert_not_called()
        self.store.path.unlink()
        with self.assertRaises(ApprovalError):
            self.store.load()

    def test_abrupt_exit_never_splits_approval_receipt_and_review_removal(self):
        self.save_first()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute(
                "INSERT INTO unpair_pending VALUES(1,'operation-b','client-a','user-a','token-a',"
                "'original-challenge','review-a',1,1)"
            )
        source = """
import os, sys
def deny(event, arguments):
    if event.startswith('socket.'):
        raise PermissionError('No network in ledger crash tests')
sys.addaudithook(deny)
from tests.test_gateway_ledger import unpaired, ORIGIN, COORDINATOR, HISTORY
from custom_components.vestahome.gateway_ledger_store import LedgerStore
store = LedgerStore(sys.argv[1], ORIGIN, COORDINATOR, HISTORY)
state = store.load()
original = store._commit
def crash(connection):
    if sys.argv[2] == 'after':
        original(connection)
    os._exit(73)
store._commit = crash
store.save(state, unpaired(state))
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
            state = self.open_store().load()
            self.assertEqual(state, paired() if phase == "before" else unpaired(paired()))
            response = state.lookup("user-a", "token-a", query("operation-b"))
            self.assertEqual(response.status, "unknown" if phase == "before" else "committed")
            with closing(sqlite3.connect(self.store.path)) as connection:
                self.assertEqual(
                    connection.execute("SELECT operation FROM unpair_pending").fetchall(),
                    [("operation-b",)] if phase == "before" else [],
                )
