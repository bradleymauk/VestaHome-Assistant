"""Atomic board/template recovery candidate over disposable stores only."""

import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from dataclasses import asdict
from unittest.mock import patch
from uuid import uuid4

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE, ROOT

from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_template_recovery import MixedRecovery
from custom_components.vestahome.template_store import TemplateStore
from custom_components.vestahome.template_wire import dispatch as template_dispatch
from tests.test_animation_player import SocketFreeTestLoop


class MixedRecoveryTests(CatalogMutationFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.text = (ROOT / "custom_components/vestahome/graphic-catalog-v1.json").read_text(
            encoding="utf-8"
        )
        self.path = self.fresh()
        self.store = self.reopen()
        self.templates = TemplateStore(self.root / "templates.sqlite3")
        state = self.templates.initialize()
        self.templates.mutate(
            "hide", str(uuid4()), state["store_id"], 0, ["warm-welcome", "birthday-greeting"]
        )
        result = self.execute("create", "Saved test", SAVED_CATEGORY_ID, board("Blue"))
        self.item = result.references[0][0]
        self.execute("delete", *result.references[0])

    def reopen(self):
        store = CatalogRepository(self.path, self.text)
        store.validate_startup()
        return store

    def execute(self, command, *args):
        token = self.store.prepare(command, *args)
        return self.store.execute(token, command, *args)

    def request(self, command="restore", boards=None, templates=None):
        state = self.templates.snapshot()
        return dict(
            command=command,
            board_ids=[self.item] if boards is None else boards,
            generation=self.store.page_items().generation,
            store_id=state["store_id"],
            template_generation=int(state["generation"]),
            template_ids=["warm-welcome"] if templates is None else templates,
            confirm=command == "purge",
        )

    def snapshot(self):
        return self.path.read_bytes(), self.templates.path.read_bytes()

    def wire_arguments(self, command="restore"):
        request = self.request(command)
        return {
            **request,
            "generation": str(request["generation"]),
            "template_generation": str(request["template_generation"]),
        }

    def wire(self, **request):
        return json.loads(
            template_dispatch(self.templates, json.dumps(request), library=self.store)
        )

    def test_wire_prepares_executes_and_reconciles_exact_descriptor(self):
        arguments = self.wire_arguments()
        token = self.wire(op="mixed_prepare", arguments=arguments)
        self.assertEqual(
            self.wire(op="mixed_reconcile", token=token, arguments=arguments), {"status": "pending"}
        )
        result = self.wire(op="mixed_execute", token=token, arguments=arguments)
        self.assertEqual(
            (result["status"], result["affected"], result["references"]), ("committed", "2", [])
        )
        self.assertEqual(self.wire(op="mixed_reconcile", token=token, arguments=arguments), result)
        before = self.snapshot()
        self.assertEqual(self.wire(op="mixed_execute", token=token, arguments=arguments), result)
        self.assertEqual(self.snapshot(), before)

    def test_wire_rejects_unknown_duplicate_and_numeric_fields_without_receipt(self):
        arguments, before = self.wire_arguments(), self.snapshot()
        for request in (
            {"op": "mixed_prepare", "arguments": {**arguments, "source": "synthetic private"}},
            {"op": "mixed_prepare", "arguments": {**arguments, "generation": 1}},
            {"op": "mixed_prepare", "arguments": {**arguments, "confirm": 0}},
            {"op": "mixed_prepare", "arguments": arguments, "token": {}},
            {"op": "mixed_execute", "arguments": arguments},
            {"op": "mixed_reconcile", "token": {}, "arguments": arguments},
        ):
            with self.subTest(request=request), self.assertRaises(LibraryError):
                self.wire(**request)
        with self.assertRaises(LibraryError):
            template_dispatch(
                self.templates, '{"op":"mixed_prepare","op":"status"}', library=self.store
            )
        self.assertEqual(self.snapshot(), before)

    def test_wire_requires_injected_library_and_purge_confirmation(self):
        arguments, before = self.wire_arguments("purge"), self.snapshot()
        with self.assertRaises(LibraryError):
            template_dispatch(
                self.templates, json.dumps({"op": "mixed_prepare", "arguments": arguments})
            )
        with self.assertRaisesRegex(LibraryError, "mixed_recovery_confirmation_required"):
            self.wire(op="mixed_prepare", arguments={**arguments, "confirm": False})
        self.assertEqual(self.snapshot(), before)

    def test_reconciliation_reads_original_receipt_even_when_template_file_is_corrupt(self):
        arguments = self.wire_arguments()
        token = self.wire(op="mixed_prepare", arguments=arguments)
        result = self.wire(op="mixed_execute", token=token, arguments=arguments)
        self.templates.path.write_bytes(b"Synthetic unavailable sidecar")
        before = self.path.read_bytes()
        self.assertEqual(self.wire(op="mixed_reconcile", token=token, arguments=arguments), result)
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            self.wire(
                op="mixed_reconcile",
                token=token,
                arguments={**arguments, "template_ids": ["birthday-greeting"]},
            )
        self.assertEqual(self.path.read_bytes(), before)

    def test_restore_commits_both_once_and_preserves_content_current_and_unselected(self):
        current = self.store.get_playground()
        request = self.request()
        owner = MixedRecovery(self.store, self.templates)
        token = owner.prepare(**request)
        result = owner.execute(token, **request)
        self.assertEqual((result.affected, result.generation), (2, request["generation"] + 1))
        self.store = self.reopen()
        self.assertEqual(self.store.get(self.item).message, board("Blue"))
        self.assertFalse(self.store.get(self.item).trashed)
        self.assertEqual(self.store.get_playground(), current)
        entries = {row["id"]: row for row in self.templates.snapshot()["entries"]}
        self.assertFalse(entries["warm-welcome"]["hidden"])
        self.assertTrue(entries["birthday-greeting"]["hidden"])
        before = self.snapshot()
        self.assertEqual(
            MixedRecovery(self.store, self.templates).execute(token, **request), result
        )
        self.assertEqual(self.snapshot(), before)

    def test_purge_requires_confirmation_then_purges_both_only(self):
        audit = AttributionStore(self.root / "attribution.sqlite3")
        scope = self.store.validate_startup().collection_id
        stamp = f"record:{self.item}:1"
        audit.record(scope, (("create", stamp, "creator"),))
        owner = MixedRecovery(self.store, self.templates, attribution=audit)
        request = self.request("purge")
        before = self.snapshot()
        with self.assertRaises(LibraryError):
            owner.prepare(**{**request, "confirm": False})
        self.assertEqual(self.snapshot(), before)
        token = owner.prepare(**request)
        result = owner.execute(token, **request)
        self.assertEqual(result.affected, 2)
        self.assertEqual(owner.reconcile(token, **request), result)
        self.assertIsNone(audit.resolve(scope, "create", stamp))
        self.store = self.reopen()
        with self.assertRaises(LibraryError):
            self.store.get(self.item)
        entries = {row["id"]: row for row in self.templates.snapshot()["entries"]}
        self.assertTrue(entries["warm-welcome"]["purged"])
        self.assertFalse(entries["birthday-greeting"]["purged"])

    def test_stale_template_rolls_back_already_staged_board_changes(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        token = owner.prepare(**request)
        state = self.templates.snapshot()
        self.templates.mutate("restore", str(uuid4()), state["store_id"], 1, ["birthday-greeting"])
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "stale_templates"):
            owner.execute(token, **request)
        self.assertEqual(self.snapshot(), before)
        self.assertIsNone(self.store.reconcile(token))
        self.assertTrue(self.store.get(self.item).trashed)

    def test_failure_after_both_stores_are_staged_rolls_back_receipt_and_payloads(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        token = owner.prepare(**request)
        before = self.snapshot()
        with patch.object(self.store, "_before_commit", side_effect=OSError("synthetic failure")):
            with self.assertRaises(LibraryStorageError):
                owner.execute(token, **request)
        self.assertEqual(self.snapshot(), before)
        self.assertIsNone(self.store.reconcile(token))
        self.assertEqual(owner.execute(token, **request).affected, 2)

    def test_original_and_linked_user_restore_before_template_in_same_transaction(self):
        replacement = self.execute(
            "replace_original", self.store.review_original(CANDLE), board("Red")
        )
        identity, revision = replacement.references[0]
        self.execute("delete", identity, revision)
        owner, request = (
            MixedRecovery(self.store, self.templates),
            self.request(boards=[identity, CANDLE, self.item]),
        )
        token = owner.prepare(**request)
        self.assertEqual(owner.execute(token, **request).affected, 4)
        self.assertFalse(self.store.get_original(CANDLE)[1].hidden)
        self.assertFalse(self.store.get(identity).trashed)
        self.assertEqual(self.store.get(identity).message, board("Red"))

    def test_lost_reply_reconciles_and_replays_original_count_after_later_edits(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        token = owner.prepare(**request)
        with patch.object(self.store, "_after_commit", side_effect=OSError("synthetic reply loss")):
            with self.assertRaises(LibraryStorageError):
                owner.execute(token, **request)
        result = self.store.reconcile(token)
        self.assertEqual(result.affected, 2)
        self.execute("rename", self.item, self.store.get(self.item).revision, "Later name")
        state = self.templates.snapshot()
        self.templates.mutate(
            "hide", str(uuid4()), state["store_id"], int(state["generation"]), ["warm-welcome"]
        )
        before = self.snapshot()
        self.assertEqual(owner.execute(token, **request), result)
        self.assertEqual(self.snapshot(), before)

    def test_reused_token_with_changed_template_descriptor_never_mutates(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        token = owner.prepare(**request)
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            owner.execute(token, **{**request, "template_ids": ["birthday-greeting"]})
        self.assertEqual(self.snapshot(), before)

    def test_stale_board_generation_never_restores_template(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        token = owner.prepare(**request)
        self.execute("create", "Later item", SAVED_CATEGORY_ID, board("Red"))
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            owner.execute(token, **request)
        self.assertEqual(self.snapshot(), before)
        self.assertIsNone(self.store.reconcile(token))

    def test_bad_second_template_and_bad_board_never_partially_change_either_store(self):
        owner = MixedRecovery(self.store, self.templates)
        for request in (
            self.request(templates=["warm-welcome", "meeting-reminder"]),
            self.request(boards=[self.item, str(uuid4())]),
        ):
            token = owner.prepare(**request)
            before = self.snapshot()
            with self.assertRaises(LibraryError):
                owner.execute(token, **request)
            self.assertEqual(self.snapshot(), before)
            self.assertIsNone(self.store.reconcile(token))

    def test_changed_template_store_identity_rejects_original_request(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        token = owner.prepare(**request)
        with closing(sqlite3.connect(self.templates.path)) as connection:
            connection.execute("UPDATE metadata SET store_id=?", (str(uuid4()),))
            connection.commit()
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "template_store_changed"):
            owner.execute(token, **request)
        self.assertEqual(self.snapshot(), before)

    def test_pruned_original_token_is_expired_not_replaced_or_replayed(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        token = owner.prepare(**request)
        owner.execute(token, **request)
        for _ in range(256):
            self.store.prepare("rename", self.item, self.store.get(self.item).revision, "Unused")
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "operation_expired"):
            owner.execute(token, **request)
        self.assertEqual(self.snapshot(), before)

    def test_unsafe_main_journal_is_rejected_without_receipt_or_mode_change(self):
        request = self.request()
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
        before = self.snapshot()
        with self.assertRaisesRegex(LibraryError, "unsafe_mixed_recovery_journal"):
            MixedRecovery(self.store, self.templates).prepare(**request)
        self.assertEqual(self.snapshot(), before)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("wal",))

    def test_locked_template_rejects_without_board_or_receipt_change(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        token = owner.prepare(**request)
        before = self.snapshot()
        with closing(sqlite3.connect(self.templates.path)) as connection:
            connection.execute("BEGIN EXCLUSIVE")
            with self.assertRaises(LibraryError):
                owner.execute(token, **request)
            connection.rollback()
        self.assertEqual(self.snapshot(), before)
        self.assertIsNone(self.store.reconcile(token))

    def test_blocking_api_refuses_event_loop_before_storage_access(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        before = self.snapshot()

        async def attempt():
            with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                owner.prepare(**request)

        asyncio.run(attempt(), loop_factory=SocketFreeTestLoop)
        self.assertEqual(self.snapshot(), before)

    def test_bounds_duplicates_and_empty_sets_fail_before_reserving_receipt(self):
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        before = self.snapshot()
        for extra in (
            {"board_ids": []},
            {"board_ids": [self.item] * 64},
            {"template_ids": []},
            {"template_ids": ["warm-welcome"] * 2},
            {"template_generation": True},
            {"confirm": 0},
            {"command": []},
        ):
            with self.subTest(extra=extra), self.assertRaises(LibraryError):
                owner.prepare(**{**request, **extra})
        self.assertEqual(self.snapshot(), before)

    def test_missing_foreign_and_other_directory_templates_never_create_or_reset(self):
        request = self.request()
        for path in (
            self.root / "missing.sqlite3",
            self.root / "foreign.sqlite3",
            self.root / "nested/templates.sqlite3",
        ):
            if path.name == "foreign.sqlite3":
                path.write_bytes(b"synthetic foreign bytes")
            owner = MixedRecovery(self.store, TemplateStore(path))
            existed = path.exists()
            before = path.read_bytes() if existed else None
            with self.assertRaises((LibraryError, LibraryStorageError)):
                owner.prepare(**request)
            self.assertEqual(path.exists(), existed)
            if existed:
                self.assertEqual(path.read_bytes(), before)

    def test_legacy_user_only_library_uses_same_transaction_not_catalog_upgrade(self):
        path = self.root / "legacy.sqlite3"
        LibraryDatabase(path).create()
        self.store = SqliteLibrary(path)
        self.store.validate_startup()
        item = self.store.create("Legacy", SAVED_CATEGORY_ID, board("Green"))
        self.store.delete(item.id, item.revision)
        self.item, self.path = item.id, path
        owner, request = MixedRecovery(self.store, self.templates), self.request()
        token = owner.prepare(**request)
        self.assertEqual(owner.execute(token, **request).affected, 2)
        self.assertFalse(self.store.get(self.item).trashed)
        with closing(sqlite3.connect(path)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (4,))

    def test_abrupt_exit_before_and_after_commit_reopens_both_with_one_original_outcome(self):
        for phase in ("before", "after"):
            with self.subTest(phase=phase):
                owner, request = MixedRecovery(self.store, self.templates), self.request()
                token = owner.prepare(**request)
                completed = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        "-B",
                        "-W",
                        "error",
                        str(ROOT / "tools/mixed_recovery_crash_child.py"),
                        phase,
                        str(self.root),
                    ],
                    input=json.dumps({"token": asdict(token), "request": request}),
                    text=True,
                    capture_output=True,
                    timeout=20,
                    env={
                        key: os.environ[key]
                        for key in ("SystemRoot", "TEMP", "TMP")
                        if key in os.environ
                    },
                )
                self.assertEqual(completed.returncode, 73, completed.stderr)
                self.store = self.reopen()
                state = self.templates.snapshot()
                hidden = next(
                    row["hidden"] for row in state["entries"] if row["id"] == "warm-welcome"
                )
                result = self.store.reconcile(token)
                self.assertEqual(self.store.get(self.item).trashed, phase == "before")
                self.assertEqual(hidden, phase == "before")
                if phase == "before":
                    self.assertIsNone(result)
                    self.assertEqual(
                        MixedRecovery(self.store, self.templates)
                        .execute(token, **request)
                        .affected,
                        2,
                    )
                    item = self.store.get(self.item)
                    self.execute("delete", item.id, item.revision)
                    state = self.templates.snapshot()
                    self.templates.mutate(
                        "hide",
                        str(uuid4()),
                        state["store_id"],
                        int(state["generation"]),
                        ["warm-welcome"],
                    )
                else:
                    self.assertEqual(result.affected, 2)
                    before = self.snapshot()
                    self.assertEqual(
                        MixedRecovery(self.store, self.templates).execute(token, **request), result
                    )
                    self.assertEqual(self.snapshot(), before)
