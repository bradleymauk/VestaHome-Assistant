"""Semantic startup admission never repairs or resets disposable Library files."""

import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_library_authority import ConnectedAuthority
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from tests.current_library_worker import ACTOR
from tests.test_connected_library import Fence


class StartupValidationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.index = 0
        self.blank = LogicalMessage.blank().to_data()

    def request(self, store, op, **fields):
        authority = ConnectedAuthority(
            ConnectedRoleStore(store.database._path.with_name("roles.sqlite3"))
        )
        return json.loads(
            dispatch(
                store.repository,
                authority,
                ACTOR,
                json.dumps(dict(version=2, op=op, **fields)),
                Fence(),
            )
        )["result"]

    def command(self, store, command, *, commit=True, **arguments):
        policy = self.request(store, "policy")
        fields = dict(
            command=command,
            arguments=arguments,
            generation=policy["generation"],
            collection=policy["collection"],
        )
        prepared = self.request(store, "prepare", **fields)
        if not commit:
            return prepared["token"]
        return self.request(
            store,
            "execute",
            **fields,
            token=prepared["token"],
            confirmed=prepared["confirmation_required"],
        )["references"]

    def remove_category(self, store, category, disposition="delete"):
        self.command(
            store,
            "delete_category",
            identity=category[0],
            revision=category[1],
            generation=self.request(store, "policy")["generation"],
            disposition=disposition,
        )

    def fresh(self):
        self.index += 1
        path = Path(self.directory.name) / f"content{self.index}" / "library.sqlite3"
        store = InstallationRepository(path)
        store.validate_startup()
        (category,) = self.command(store, "add_category", name="Private birthday")
        (item,) = self.command(
            store, "create", name="Private candle", category_id=category[0], message=self.blank
        )
        return path, store, category, item

    def corrupt(self, path, statement, args=()):
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(statement, args)

    def assert_preserved_rejection(self, path, store, code="invalid_library_store"):
        before = hashlib.sha256(path.read_bytes()).digest()
        with self.assertRaisesRegex(LibraryStorageError, code) as error:
            store.validate_startup()
        self.assertNotIn("Private", str(error.exception))
        self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)

    def test_valid_populated_recovery_markers_pending_and_reopened_receipts(self):
        path, store, category, item = self.fresh()
        _, recovery = self.command(
            store,
            "overwrite",
            identity=item[0],
            revision=item[1],
            message=LogicalMessage([["Red"] * 22 for _ in range(6)]).to_data(),
        )
        self.remove_category(store, category)
        self.command(store, "restore", identity=recovery[0], revision=recovery[1])
        original = self.command(store, "add_category", name="Unused", commit=False)
        (purged,) = self.command(
            store, "create", name="Purge", category_id=SAVED_CATEGORY_ID, message=self.blank
        )
        (deleted,) = self.command(store, "delete", identity=purged[0], revision=purged[1])
        self.command(store, "purge", identity=deleted[0], revision=deleted[1])
        before = path.read_bytes()
        reopened = InstallationRepository(path)
        report = reopened.validate_existing()
        self.assertEqual(str(report.generation), self.request(store, "policy")["generation"])
        self.assertIsNone(self.request(reopened, "reconcile", token=original))
        self.assertNotIn("Private", repr(report))
        self.assertEqual(path.read_bytes(), before)

    def test_semantic_record_corruption_is_rejected_without_changes(self):
        statements = (
            "UPDATE items SET payload='invalid'",
            "UPDATE items SET name_key=x'00'",
            "UPDATE categories SET name_key=x'00' WHERE name='Private birthday'",
            "UPDATE items SET captured_utc='2026-01-01'",
            "UPDATE items SET category_id='00000000-0000-0000-0000-000000000099'",
            "UPDATE collection SET next_order=0",
            "UPDATE collection SET category_count=category_count+1",
            "UPDATE categories SET position=position+10",
            "UPDATE categories SET active=0 WHERE name='Private birthday'",
            "UPDATE items SET name=printf('%1000s','x')",
            "UPDATE items SET id='not-an-identity'",
            "INSERT INTO markers SELECT id,revision FROM items",
        )
        for statement in statements:
            with self.subTest(statement=statement):
                path, store, *_ = self.fresh()
                self.corrupt(path, statement)
                self.assert_preserved_rejection(path, store)

    def test_missing_index_extra_object_and_schema_version_fail_closed(self):
        for statement in (
            "DROP INDEX active_item_names",
            "CREATE TABLE unexpected(value TEXT)",
            "PRAGMA user_version=2",
        ):
            with self.subTest(statement=statement):
                path, store, *_ = self.fresh()
                self.corrupt(path, statement)
                self.assert_preserved_rejection(
                    path,
                    store,
                    "unsupported_library_schema"
                    if "user_version" in statement
                    else "invalid_library_store",
                )

    def test_receipt_window_nonce_fingerprint_and_outcome_corruption(self):
        statements = (
            "DELETE FROM receipts",
            "UPDATE receipts SET sequence=9 WHERE sequence=1",
            "DELETE FROM connected_operations WHERE sequence=1",
            "UPDATE receipts SET nonce='invalid'",
            "UPDATE receipts SET result='[999,[],null]'",
            "UPDATE receipts SET result='[0,[],true]'",
            "UPDATE receipts SET result='[0,[],null,0]'",
            "UPDATE receipts SET result='[0,[[\"00000000-0000-0000-0000-000000000099\",1]],null]'",
            "UPDATE receipts SET result='[0,[[\"not-an-identity\",1]],null]'",
        )
        for statement in statements:
            with self.subTest(statement=statement):
                path, store, *_ = self.fresh()
                self.corrupt(path, statement)
                self.assert_preserved_rejection(path, store)

    def test_receipt_revision_cannot_be_ahead_of_referenced_record(self):
        path, store, _, (identity, _) = self.fresh()
        self.corrupt(
            path,
            "UPDATE receipts SET result=? WHERE sequence=2",
            (f'[2,[["{identity}",999]],null]',),
        )
        self.assert_preserved_rejection(path, store)

    def test_removed_category_and_minimal_marker_validation(self):
        for table, column in (("categories", "id"), ("markers", "id")):
            path, store, category, item = self.fresh()
            (deleted,) = self.command(store, "delete", identity=item[0], revision=item[1])
            self.command(store, "purge", identity=deleted[0], revision=deleted[1])
            self.remove_category(store, category)
            self.corrupt(
                path,
                f"UPDATE {table} SET {column}='bad' WHERE id=?",
                (category[0] if table == "categories" else item[0],),
            )
            self.assert_preserved_rejection(path, store)

    def test_missing_file_is_not_initialized(self):
        path = Path(self.directory.name) / "missing.sqlite3"
        with self.assertRaises(LibraryStorageError):
            InstallationRepository(path).validate_existing()
        self.assertFalse(path.exists())

    def test_deadline_fails_incomplete_without_repair(self):
        path, store, *_ = self.fresh()
        with patch(
            "custom_components.vestahome.library_validation.time.monotonic",
            side_effect=[0] + [31] * 100,
        ):
            self.assert_preserved_rejection(path, store, "library_validation_incomplete")

    def test_pending_receipt_and_reordered_records_validate(self):
        _, store, category, _ = self.fresh()
        (second,) = self.command(store, "add_category", name="Second")
        identities = [row["id"] for row in self.request(store, "categories")["entries"]]
        identities.remove(second[0])
        identities.insert(identities.index(category[0]), second[0])
        self.command(
            store,
            "reorder_categories",
            identities=identities,
            generation=self.request(store, "policy")["generation"],
        )
        self.command(store, "add_category", name=str(uuid4()), commit=False)
        store.validate_startup()

    def test_sqlite_owned_planner_statistics_are_not_an_unknown_user_table(self):
        path, store, *_ = self.fresh()
        self.corrupt(path, "ANALYZE")
        store.validate_startup()
