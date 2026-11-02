"""Strict approval metadata and transactional faults over disposable files only."""

import json
import os
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome.gateway_approval_store import (
    APPLICATION_ID,
    ApprovalStore,
    _plain,
)
from custom_components.vestahome.gateway_approvals import MAX_REVISION, ApprovalError, ApprovalState
from custom_components.vestahome.gateway_authorization import SCOPES

ORIGIN = "https://synthetic.invalid:8123"
COORDINATOR = "synthetic-coordinator"


def initial():
    return ApprovalState(ORIGIN, COORDINATOR)


def approved(state=None, *, token="token-a", client="client-a"):
    return (state or initial()).approve("user-a", token, client, SCOPES, frozenset({"board-a"}))


class ModelTests(unittest.TestCase):
    def test_complete_private_roundtrip_and_repr_redaction(self):
        state = approved()
        self.assertEqual(ApprovalState.decode(state.encode()), state)
        self.assertNotIn("token-a", repr(state))
        self.assertNotIn("token-a", repr(state.rows[0]))
        self.assertIn("token_id", state.encode())
        self.assertNotIn("access_token", state.encode())

    def test_unpair_repair_increases_epoch_and_rejects_stale_unpair(self):
        first = approved()
        removed = first.unpair("client-a", 1)
        next_state = approved(removed)
        self.assertEqual(removed.rows, ())
        self.assertEqual(next_state.rows[0].epoch, 3)
        for epoch in (1, True, "3"):
            with self.assertRaises(ApprovalError):
                next_state.unpair("client-a", epoch)

    def test_duplicate_token_client_or_epoch_and_unknown_grants_are_rejected(self):
        state = approved()
        for token, client in (("token-a", "client-b"), ("token-b", "client-a")):
            with self.assertRaises(ApprovalError):
                approved(state, token=token, client=client)
        for field, value in (
            ("scopes", frozenset({"publish"})),
            ("scopes", frozenset()),
            ("boards", frozenset({"invalid/board"})),
            ("epoch", True),
        ):
            with self.assertRaises(ApprovalError):
                replace(state, rows=(replace(state.rows[0], **{field: value}),))

    def test_revision_overflow_and_boolean_revision_never_mutate_original(self):
        state = replace(approved(), revision=MAX_REVISION)
        with self.assertRaises(ApprovalError):
            state.unpair("client-a", 1)
        with self.assertRaises(ApprovalError):
            approved(state, token="token-b", client="client-b")
        with self.assertRaises(ApprovalError):
            replace(state, revision=True)
        self.assertEqual(state.revision, MAX_REVISION)

    def test_duplicate_unknown_future_and_wrong_type_documents_are_rejected(self):
        document = json.loads(approved().encode())
        malformed = [
            '{"version":1,"version":1}',
            "[]",
            "null",
            json.dumps(document | {"version": 2}),
            json.dumps(document | {"version": True}),
            json.dumps(document | {"unknown": "synthetic-private"}),
            json.dumps(document | {"revision": "1"}),
            json.dumps(document | {"registrations": document["registrations"] * 2}),
        ]
        for payload in malformed:
            with (
                self.subTest(payload=payload[:12]),
                self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"),
            ):
                ApprovalState.decode(payload)

    def test_row_duplicate_lists_extra_fields_and_malformed_identities_fail_closed(self):
        document = json.loads(approved().encode())
        row = document["registrations"][0]
        for change in (
            {"scopes": ["content", "content"]},
            {"boards": ["board-a", "board-a"]},
            {"token_id": None},
            {"epoch": False},
            {"token": "synthetic-private"},
        ):
            with self.assertRaises(ApprovalError):
                ApprovalState.decode(json.dumps(document | {"registrations": [row | change]}))

    def test_protected_origin_is_exact_context_not_an_http_upgrade_or_path(self):
        for origin in (
            "ftp://synthetic.invalid",
            "https://user:secret@synthetic.invalid",
            "https://synthetic.invalid/a/..",
            "https://synthetic.invalid?secret",
            "https://synthetic.invalid#secret",
            "https://synthetic.invalid:0",
            "https://synthetic.invalid:65536",
            "https://syn thetic.invalid",
            "https://synthetic..invalid",
            "https://[::1]extra",
            "https://synthetic.invalid:",
            "https://synthetic.invalid/\u200b",
        ):
            with self.subTest(origin=origin[:8]), self.assertRaises(ApprovalError):
                ApprovalState(origin, COORDINATOR)
        self.assertEqual(ApprovalState("https://127.0.0.1:8123/", COORDINATOR).revision, 0)

    def test_lan_http_origin_roundtrip_preserves_scheme_and_rejects_public_literals(self):
        for origin in ("http://ha.local:8123", "http://192.168.1.2:8123/", "https://ha.local/"):
            state = ApprovalState(origin, COORDINATOR)
            self.assertEqual(ApprovalState.decode(state.encode()).origin, origin)
        for origin in ("http://8.8.8.8", "https://8.8.8.8", "http://0.0.0.0", "http://[::1]"):
            with self.subTest(origin=origin), self.assertRaises(ApprovalError):
                ApprovalState(origin, COORDINATOR)

    def test_invalid_new_client_is_rejected_before_sorting_private_rows(self):
        with self.assertRaises(ApprovalError):
            approved(approved(), token="token-b", client=None)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vestahome-approval-test-")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "private-approvals"
        self.store = self.open_store()
        self.empty = initial()
        self.proposed = approved()

    def open_store(self, *, origin=ORIGIN, coordinator=COORDINATOR):
        return ApprovalStore(self.directory, origin, coordinator)

    def save_first(self):
        self.assertEqual(self.store.load(), self.empty)
        self.assertEqual(self.store.save(self.empty, self.proposed), self.proposed)

    def test_construction_and_first_read_create_nothing_then_commit_reopens_exactly(self):
        self.assertFalse(self.directory.exists())
        self.assertEqual(self.store.load(), self.empty)
        self.assertFalse(self.directory.exists())
        self.store.save(self.empty, self.proposed)
        self.assertEqual(self.open_store().load(), self.proposed)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.directory.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(self.store.path.stat().st_mode), 0o600)

    def test_save_requires_successful_read_and_malformed_files_never_reset(self):
        with self.assertRaises(ApprovalError):
            self.store.save(self.empty, self.proposed)
        self.directory.mkdir()
        self.store.path.write_bytes(b"synthetic private corrupt file")
        before = self.store.path.read_bytes()
        with self.assertRaisesRegex(ApprovalError, "^gateway_approval_unconfirmed$"):
            self.store.load()
        with self.assertRaises(ApprovalError):
            self.store.save(self.empty, self.proposed)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.store.path.unlink()
        with self.assertRaises(ApprovalError):
            self.store.load()

    def test_partial_directory_and_wrong_context_are_not_fresh_installations(self):
        self.directory.mkdir()
        with self.assertRaises(ApprovalError):
            self.store.load()
        self.directory.rmdir()
        self.store = self.open_store()
        self.save_first()
        for values in ({"origin": "https://other.invalid"}, {"coordinator": "other"}):
            with self.assertRaises(ApprovalError):
                self.open_store(**values).load()

    def test_compare_and_save_rejects_another_instances_stale_approval(self):
        self.save_first()
        other = self.open_store()
        other.load()
        next_state = approved(self.proposed, token="token-b", client="client-b")
        self.store.save(self.proposed, next_state)
        with self.assertRaises(ApprovalError):
            other.save(self.proposed, self.proposed.unpair("client-a", 1))
        self.assertEqual(other.load(), next_state)

    def test_competing_writers_commit_only_one_expected_revision(self):
        self.save_first()
        stores = [self.open_store(), self.open_store()]
        for store in stores:
            store.load()
        barrier = Barrier(2, timeout=5)

        def save(index):
            barrier.wait()
            try:
                return stores[index].save(
                    self.proposed,
                    approved(self.proposed, token=f"token-{index}", client=f"client-{index}"),
                )
            except ApprovalError:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, (0, 1)))
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(self.open_store().load().revision, 2)

    def test_competing_first_use_cannot_replace_the_winning_registration(self):
        stores = [self.open_store(), self.open_store()]
        for store in stores:
            self.assertEqual(store.load(), self.empty)
        barrier = Barrier(2, timeout=5)

        def save(index):
            barrier.wait()
            try:
                return stores[index].save(
                    self.empty, approved(token=f"token-{index}", client=f"client-{index}")
                )
            except ApprovalError:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, (0, 1)))
        committed = [result for result in results if result is not None]
        self.assertEqual(len(committed), 1)
        self.assertEqual(self.open_store().load(), committed[0])

    def test_failure_before_commit_rolls_back_and_blocks_save_until_reload(self):
        self.save_first()
        next_state = self.proposed.unpair("client-a", 1)
        with patch.object(self.store, "_commit", side_effect=OSError("synthetic-private")):
            with self.assertRaises(ApprovalError):
                self.store.save(self.proposed, next_state)
        with self.assertRaises(ApprovalError):
            self.store.save(self.proposed, next_state)
        self.assertEqual(self.store.load(), self.proposed)
        self.store.save(self.proposed, next_state)
        self.assertEqual(self.open_store().load(), next_state)

    def test_failure_after_commit_is_uncertain_and_reloads_original_completed_intent(self):
        self.save_first()
        next_state = self.proposed.unpair("client-a", 1)
        original = self.store._commit

        def uncertain(connection):
            original(connection)
            raise OSError("synthetic-private")

        with patch.object(self.store, "_commit", side_effect=uncertain):
            with self.assertRaises(ApprovalError):
                self.store.save(self.proposed, next_state)
        with self.assertRaises(ApprovalError):
            self.store.save(self.proposed, next_state)
        self.assertEqual(self.store.load(), next_state)
        self.assertEqual(self.store.load().rows, ())

    def test_failed_first_commit_keeps_partial_file_and_never_becomes_empty_success(self):
        self.store.load()
        with patch.object(self.store, "_commit", side_effect=OSError("synthetic-private")):
            with self.assertRaises(ApprovalError):
                self.store.save(self.empty, self.proposed)
        self.assertTrue(self.store.path.exists())
        with self.assertRaises(ApprovalError):
            self.open_store().load()

    def test_future_schema_extra_objects_and_duplicate_document_members_are_rejected(self):
        self.save_first()
        for sql, parameters in (
            ("PRAGMA user_version=2", ()),
            ("CREATE TABLE unexpected(secret TEXT)", ()),
            ("UPDATE approvals SET document=?", ('{"version":1,"version":1}',)),
        ):
            backup = self.store.path.read_bytes()
            with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
                connection.execute(sql, parameters)
            with self.assertRaises(ApprovalError):
                self.open_store().load()
            self.store.path.write_bytes(backup)

    def test_in_process_rollback_is_rejected_even_after_an_intervening_failure(self):
        self.save_first()
        old = self.store.path.read_bytes()
        next_state = self.proposed.unpair("client-a", 1)
        self.store.save(self.proposed, next_state)
        with patch.object(self.store, "_exists", side_effect=OSError("synthetic-private")):
            with self.assertRaises(ApprovalError):
                self.store.load()
        self.store.path.write_bytes(old)
        with self.assertRaises(ApprovalError):
            self.store.load()

    def test_reparse_metadata_and_foreign_database_are_refused(self):
        with patch.object(
            Path,
            "lstat",
            return_value=SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=1024),
        ):
            with self.assertRaises(ApprovalError):
                _plain(self.store.path)
        self.save_first()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            connection.execute(f"PRAGMA application_id={APPLICATION_ID + 1}")
        foreign = self.open_store()
        before = self.store.path.read_bytes()
        with patch.object(foreign, "_connect") as connect:
            with self.assertRaises(ApprovalError):
                foreign.load()
            connect.assert_not_called()
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_semantically_valid_private_document_corruption_fails_digest_validation(self):
        self.save_first()
        with closing(sqlite3.connect(self.store.path, autocommit=True)) as connection:
            altered = self.proposed.encode().replace("board-a", "board-b")
            connection.execute("UPDATE approvals SET document=?", (altered,))
        with self.assertRaises(ApprovalError):
            self.open_store().load()

    def test_payload_budget_failure_never_writes_or_truncates_prior_approval(self):
        self.save_first()
        next_state = self.proposed.unpair("client-a", 1)
        with patch("custom_components.vestahome.gateway_approvals.MAX_BYTES", 1):
            with self.assertRaises(ApprovalError):
                self.store.save(self.proposed, next_state)
        self.assertEqual(self.open_store().load(), self.proposed)

    def test_blocking_store_calls_reject_an_active_event_loop(self):
        with patch(
            "custom_components.vestahome.gateway_approval_store.asyncio.get_running_loop",
            return_value=object(),
        ):
            with self.assertRaises(ApprovalError):
                self.store.load()
        self.assertFalse(self.directory.exists())

    def test_wal_auxiliary_and_oversized_files_are_not_silently_admitted(self):
        self.save_first()
        auxiliary = self.store.path.with_name(self.store.path.name + "-wal")
        auxiliary.write_bytes(b"synthetic")
        with self.assertRaises(ApprovalError):
            self.store.load()
        auxiliary.unlink()
        with patch("custom_components.vestahome.gateway_approval_store.MAX_DATABASE_BYTES", 1):
            with self.assertRaises(ApprovalError):
                self.store.load()

    def test_abrupt_exit_before_and_after_commit_reopens_one_complete_generation(self):
        self.save_first()
        source = """
import os, sys
def deny(event, arguments):
    if event.startswith('socket.'):
        raise PermissionError('Network access is forbidden in approval crash tests.')
sys.addaudithook(deny)
from custom_components.vestahome.gateway_approval_store import ApprovalStore
store = ApprovalStore(sys.argv[1], sys.argv[2], sys.argv[3])
state = store.load()
original = store._commit
def crash(connection):
    if sys.argv[4] == 'after':
        original(connection)
    os._exit(73)
store._commit = crash
store.save(state, state.unpair('client-a', 1))
"""
        for phase in ("before", "after"):
            result = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-W",
                    "error",
                    "-c",
                    source,
                    str(self.directory),
                    ORIGIN,
                    COORDINATOR,
                    phase,
                ],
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
            self.assertEqual(result.returncode, 73)
            reopened = self.open_store().load()
            self.assertEqual(
                reopened,
                self.proposed if phase == "before" else self.proposed.unpair("client-a", 1),
            )
