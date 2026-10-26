"""Explicit offline upgrade/inverse over disposable populated legacy catalogs."""

import hashlib
import json
import unittest
from contextlib import closing
from unittest.mock import patch
from uuid import uuid4

from test_catalog_mutations import CatalogMutationFixture, board
from test_catalog_storage import CANDLE

from custom_components.vestahome import library_catalog_upgrade as upgrade
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_catalog_schema import catalog_statements
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_schema import schema_statements


class UpgradeFixture(CatalogMutationFixture):
    def legacy(self):
        path = self.fresh()
        store = CatalogRepository(path, self.text, new_id=self.new_id, now=self.now)
        store.validate_startup()

        def command(name, *args):
            token = store.prepare(name, *args)
            return store.execute(token, name, *args)

        review = store.review_original(CANDLE)
        command("replace_original", review, board("Blue"))
        user = command("create", "Synthetic saved", SAVED_CATEGORY_ID, board("Red"))
        deleted = command("create", "Synthetic deleted", SAVED_CATEGORY_ID, board("Green"))
        identity = deleted.references[0][0]
        command("delete", identity, store.get(identity).revision)
        store.publish_playground(board("White"), 0)
        self.pending_args = ("Synthetic pending", SAVED_CATEGORY_ID, board("Violet"))
        self.pending = store.prepare("create", *self.pending_args)
        with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
            connection.execute("DROP TABLE catalog_deletions")
            connection.execute("PRAGMA user_version=5")
        self.user = user.references[0][0]
        self.before = self.rows(path)
        self.review = upgrade.inspect_catalog(path)
        self.backup = self.root / "before-upgrade.sqlite3"
        self.pins = (self.review["collection_id"], int(self.review["generation"]))
        return path

    @staticmethod
    def rows(path):
        with closing(LibraryDatabase(path)._connect(readonly=True)) as connection:
            return {
                table: connection.execute(f"SELECT * FROM {table} ORDER BY {key}").fetchall()
                for table, key in upgrade.TABLE_KEYS
            }

    def change(self, path, *, rollback=False, backup=None, generation=None, **options):
        return upgrade.maintain_catalog(
            path,
            self.backup if backup is None else backup,
            self.pins[0],
            self.pins[1] + int(rollback) if generation is None else generation,
            rollback=rollback,
            host_stopped=True,
            clients_closed=True,
            confirm=True,
            **options,
        )

    @staticmethod
    def fail_at(phase):
        def fail(name):
            if name == phase:
                raise OSError("synthetic private failure")

        return fail


class CatalogUpgradeTests(UpgradeFixture, unittest.TestCase):
    def test_legacy_admission_uses_the_exact_committed_schema_five_sql(self):
        # Independent frozen SQL fingerprint from cd7d4f7, before schema six.
        statements = schema_statements() + catalog_statements(version=5)
        self.assertEqual(
            hashlib.sha256("\n".join(statements).encode("utf-8")).hexdigest(),
            "88156a4d3da5c1a487cbdc52c9ac0fe2c5731a0539cd06258be243c8879befb3",
        )

    def test_pending_receipt_is_preserved_without_executing_it_during_upgrade(self):
        path = self.legacy()
        self.change(path)
        self.assertEqual(self.rows(path)["items"], self.before["items"])
        self.assertEqual(self.rows(path)["receipts"], self.before["receipts"])
        owner = CatalogRepository(path, self.text)
        owner.validate_startup()
        result = owner.execute(self.pending, "create", *self.pending_args)
        self.assertEqual(result.generation, self.pins[1] + 2)
        self.assertEqual(owner.execute(self.pending, "create", *self.pending_args), result)
        with self.assertRaisesRegex(LibraryError, "catalog_upgrade_changed"):
            self.change(path, rollback=True)

    def test_failed_native_backup_retains_partial_artifact_and_never_changes_source(self):
        path = self.legacy()
        original = path.read_bytes()

        def failure(*_args, **_kwargs):
            self.backup.write_bytes(b"partial synthetic copy")
            raise LibraryStorageError("backup_incomplete")

        with patch.object(LibraryDatabase, "_backup", side_effect=failure):
            with self.assertRaisesRegex(LibraryStorageError, "backup_incomplete"):
                self.change(path)
        self.assertEqual(path.read_bytes(), original)
        with self.assertRaises((LibraryError, LibraryStorageError)):
            self.change(path)
        self.assertEqual(self.backup.read_bytes(), b"partial synthetic copy")

    def test_missing_backup_after_verification_prevents_source_commit(self):
        path = self.legacy()

        def remove(name):
            if name == "backup_verified":
                self.backup.unlink()

        with patch.object(upgrade, "_phase", side_effect=remove):
            with self.assertRaises(LibraryStorageError):
                self.change(path)
        self.assertEqual(self.rows(path), self.before)
        self.assertEqual(upgrade.inspect_catalog(path)["schema_version"], 5)

    def test_later_deletion_metadata_cannot_be_lost_even_with_unchanged_generation(self):
        path = self.legacy()
        self.change(path)
        with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
            connection.execute(
                "INSERT INTO catalog_deletions VALUES (?,?)", (CANDLE, "2026-01-01T00:00:00Z")
            )
        for rollback in (False, True):
            with self.assertRaisesRegex(LibraryError, "catalog_upgrade_changed"):
                self.change(path, rollback=rollback)
        self.assertEqual(upgrade.inspect_catalog(path)["schema_version"], 6)

    def test_populated_upgrade_backup_inverse_and_retries_preserve_all_old_rows(self):
        path = self.legacy()
        original_bytes = path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            InstallationRepository(path).validate_startup()
        self.assertEqual(path.read_bytes(), original_bytes)
        result = self.change(path)
        self.assertEqual(result["result"], "catalog_upgraded")
        self.assertEqual(
            (result["schema_version"], int(result["generation"])), (6, self.pins[1] + 1)
        )
        self.assertEqual(self.rows(self.backup), self.before)
        backup_bytes = self.backup.read_bytes()
        after = self.rows(path)
        for table in after.keys() - {"collection"}:
            self.assertEqual(after[table], self.before[table])
        owner = InstallationRepository(path)
        owner.validate_startup()
        self.assertTrue(owner.catalog_supported)
        page = owner.page_items(trashed=True, include_details=True, recent=True)
        self.assertIsNone(next(entry for entry in page.entries if entry.id == CANDLE).deleted_utc)
        self.assertEqual(self.change(path)["result"], "catalog_already_upgraded")
        self.assertEqual(self.change(path, rollback=True)["result"], "catalog_rolled_back")
        self.assertEqual(self.rows(path), self.before)
        self.assertEqual(self.backup.read_bytes(), backup_bytes)
        self.assertEqual(self.change(path, rollback=True)["result"], "catalog_original_retained")
        self.assertEqual(self.change(path)["result"], "catalog_upgraded")

    def test_stale_pins_foreign_schemas_and_confirmation_fail_before_backup_or_changes(self):
        path = self.legacy()
        before = path.read_bytes()
        for identity, generation, flags in (
            (str(uuid4()), self.pins[1], (True, True, True)),
            (self.pins[0], self.pins[1] + 1, (True, True, True)),
            (self.pins[0], self.pins[1], (False, True, True)),
            (self.pins[0], self.pins[1], (True, False, True)),
            (self.pins[0], self.pins[1], (True, True, False)),
        ):
            with self.assertRaises(LibraryError):
                upgrade.maintain_catalog(
                    path,
                    self.backup,
                    identity,
                    generation,
                    host_stopped=flags[0],
                    clients_closed=flags[1],
                    confirm=flags[2],
                )
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(self.backup.exists())
        for version in (4, 7):
            self.corrupt(path, f"PRAGMA user_version={version}")
            before = path.read_bytes()
            with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
                self.change(path)
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(self.backup.exists())

    def test_partial_or_wrong_backup_is_never_overwritten(self):
        path = self.legacy()
        self.backup.write_bytes(b"incomplete private backup")
        before = path.read_bytes()
        with self.assertRaises((LibraryStorageError, LibraryError)):
            self.change(path)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.backup.read_bytes(), b"incomplete private backup")
        self.assertEqual(self.rows(path), self.before)

    def test_backup_failure_and_transaction_failures_leave_original_and_allow_exact_retry(self):
        for phase in ("backup_verified", "upgrade_ddl", "upgrade_before_commit"):
            with self.subTest(phase=phase):
                path = self.legacy()
                self.backup = self.root / (path.stem + "-backup.sqlite3")
                with patch.object(upgrade, "_phase", side_effect=self.fail_at(phase)):
                    with self.assertRaisesRegex(
                        LibraryStorageError, "catalog_maintenance_unavailable"
                    ):
                        self.change(path)
                self.assertEqual(self.rows(path), self.before)
                self.assertEqual(upgrade.inspect_catalog(path)["schema_version"], 5)
                self.assertEqual(self.rows(self.backup), self.before)
                self.assertEqual(self.change(path)["result"], "catalog_upgraded")

    def test_lost_upgrade_reply_and_failed_inverse_reconcile_without_replaying(self):
        path = self.legacy()
        with patch.object(upgrade, "_phase", side_effect=self.fail_at("upgrade_after_commit")):
            with self.assertRaises(LibraryStorageError):
                self.change(path)
        self.assertEqual(self.change(path)["result"], "catalog_already_upgraded")
        for phase in ("rollback_ddl", "rollback_before_commit"):
            with patch.object(upgrade, "_phase", side_effect=self.fail_at(phase)):
                with self.assertRaises(LibraryStorageError):
                    self.change(path, rollback=True)
            self.assertEqual(upgrade.inspect_catalog(path)["schema_version"], 6)
        with patch.object(upgrade, "_phase", side_effect=self.fail_at("rollback_after_commit")):
            with self.assertRaises(LibraryStorageError):
                self.change(path, rollback=True)
        self.assertEqual(self.change(path, rollback=True)["result"], "catalog_original_retained")
        self.assertEqual(self.rows(path), self.before)

    def test_rollback_and_upgrade_retry_refuse_later_edits(self):
        path = self.legacy()
        self.change(path)
        store = CatalogRepository(path, self.text)
        store.validate_startup()
        item = store.get(self.user)
        token = store.prepare("rename", item.id, item.revision, "Later edit")
        store.execute(token, "rename", item.id, item.revision, "Later edit")
        after = self.rows(path)
        for rollback in (False, True):
            with self.assertRaisesRegex(LibraryError, "catalog_upgrade_changed"):
                self.change(path, rollback=rollback)
            self.assertEqual(self.rows(path), after)
        self.assertEqual(self.rows(self.backup), self.before)

    def test_changed_source_after_backup_and_same_generation_tamper_are_rejected(self):
        path = self.legacy()

        def race(phase):
            if phase == "backup_verified":
                self.corrupt(path, "UPDATE collection SET generation=generation+1")

        with patch.object(upgrade, "_phase", side_effect=race):
            with self.assertRaisesRegex(LibraryError, "catalog_upgrade_changed"):
                self.change(path)
        self.assertEqual(upgrade.inspect_catalog(path)["schema_version"], 5)
        self.assertEqual(self.rows(self.backup), self.before)
        self.corrupt(path, "UPDATE collection SET generation=generation-1")
        with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
            connection.execute("UPDATE playground SET payload=?", (board("Violet").to_json(),))
        with self.assertRaisesRegex(LibraryError, "catalog_upgrade_backup_mismatch"):
            self.change(path)

    def test_bad_schema_manifest_paths_and_timeout_never_reset(self):
        path = self.legacy()
        for backup in (path, self.root / "missing" / "backup.sqlite3"):
            with self.assertRaisesRegex(LibraryError, "invalid_catalog_upgrade_path"):
                self.change(path, backup=backup)
        for timeout in (True, 0, 61):
            with self.assertRaises(LibraryError):
                self.change(path, timeout=timeout)
        manifest = json.loads(self.text)
        manifest["revision"] += 1
        with patch.object(upgrade, "packaged_catalog", return_value=json.dumps(manifest)):
            with self.assertRaises(LibraryStorageError):
                self.change(path)
        self.corrupt(path, "CREATE TABLE unexpected(value TEXT)")
        before = path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.change(path)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse(self.backup.exists())
