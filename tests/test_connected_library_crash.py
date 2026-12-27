"""Abrupt-exit and backup faults through the installed Library protocol."""

import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.vestahome import library_database
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_library_schema import OPERATION_PRODUCT_VERSION
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_database import (
    APPLICATION_ID,
    BACKUP_TIMEOUT_SECONDS,
    LibraryStorageError,
)
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.publication_author import ASSISTANT_ACTOR
from tests import owned_merge_backup_fixture as merge
from tests.test_connected_library import ROOT, Fence

PRODUCTS = ("Flagship", "Note")
ACTOR = ServerActor(None, "crash-admin", "crash-browser", True)


class ConnectedLibraryCrashTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="vestahome-connected-library-crash-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "content" / "library.sqlite3"

    def reopen(self):
        installation = InstallationRepository(self.path)
        installation.validate_startup()
        self.repository = installation.repository
        self.authority = ConnectedAuthority(
            ConnectedRoleStore(self.path.with_name("roles.sqlite3"))
        )

    def child(self, phase, request=None):
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=self.directory.name, TMP=self.directory.name)
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-W",
                "error",
                str(ROOT / "tools/connected_library_crash_child.py"),
                phase,
                str(self.path),
            ],
            input=json.dumps(request).encode(),
            capture_output=True,
            timeout=20,
            env=environment,
            cwd=ROOT,
        )
        self.assertEqual(result.returncode, 73, result.stderr.decode())
        self.assertEqual((result.stdout, result.stderr), (b"", b""))

    def send(self, request, *, actor=ACTOR, repository=None):
        return json.loads(
            dispatch(
                repository or self.repository, self.authority, actor, json.dumps(request), Fence()
            )
        )["result"]

    def read(self, op, product="Flagship", **values):
        request = {"version": 2, "op": op, **values}
        if product == "Note":
            request["product"] = product
        return self.send(request)

    def prepare(self, command, arguments, product="Flagship"):
        policy = self.read("policy")
        fields = {
            "version": 2,
            "command": command,
            "arguments": arguments,
            "collection": policy["collection"],
            "generation": policy["generation"],
        }
        if product == "Note":
            fields["product"] = product
        token = self.send(fields | {"op": "prepare"})["token"]
        return fields | {"op": "execute", "token": token, "confirmed": True}

    def original(self, request, *, actor=ACTOR, repository=None):
        fields = {"version": 2, "op": "reconcile", "token": request["token"]}
        if "product" in request:
            fields["product"] = request["product"]
        return self.send(fields, actor=actor, repository=repository)

    @staticmethod
    def frame(product, color="Blank"):
        return (
            NoteMessage([[color] * 15 for _ in range(3)])
            if product == "Note"
            else LogicalMessage([[color] * 22 for _ in range(6)])
        ).to_data()

    def create(self, name, product="Flagship", category=SAVED_CATEGORY_ID):
        return self.send(
            self.prepare(
                "create",
                {"name": name, "category_id": category, "message": self.frame(product)},
                product,
            )
        )["references"][0][0]

    def stored(self, identity, product="Flagship"):
        return self.read("get", product, identity=identity)

    def items(self, product, *, deleted=False):
        return self.read("items", product, trashed=deleted)["entries"]

    def test_owned_merge_process_exit_recovers_only_committed_original(self):
        self.reopen()
        merge.enroll(self.repository)
        for phase in ("before", "after"):
            with self.subTest(phase=phase):
                before = self.repository.validate_startup()
                value = merge.proposal(before.collection_id)
                self.child("merge-" + phase, value)
                self.reopen()
                lookup = merge.original_request(value)
                original = merge.exchange(self.repository, lookup)
                if phase == "before":
                    self.assertIsNone(original)
                    self.assertEqual(before, self.repository.validate_startup())
                else:
                    after = self.repository.validate_startup()
                    self.assertEqual(original["state"], "committed")
                    self.assertEqual(after.generation, before.generation + 1)
                    self.assertEqual(original, merge.exchange(self.repository, lookup))
                    self.assertEqual(after, self.repository.validate_startup())

    def test_create_and_overwrite_recover_the_exact_receipt_for_both_products(self):
        for product in PRODUCTS:
            for phase in ("before", "after", "archive"):
                with self.subTest(product=product, phase=phase):
                    self.path = self.path.parent.parent / f"{product}-{phase}" / "library.sqlite3"
                    self.reopen()
                    creation = self.prepare(
                        "create",
                        {
                            "name": "Crash fixture",
                            "category_id": SAVED_CATEGORY_ID,
                            "message": self.frame(product),
                        },
                        product,
                    )
                    if phase != "archive":
                        self.child(phase, creation)
                        self.reopen()
                        self.assertEqual(self.original(creation) is not None, phase == "after")
                    created = self.send(creation)
                    self.assertEqual(self.original(creation), created)
                    self.assertEqual(self.send(creation), created)
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        self.original(
                            creation, actor=ServerActor(None, "other-admin", "other-browser", True)
                        )
                    identity, revision = created["references"][0]
                    overwrite = self.prepare(
                        "overwrite",
                        {
                            "identity": identity,
                            "revision": revision,
                            "message": self.frame(product, "Red"),
                        },
                        product,
                    )
                    self.child(phase, overwrite)
                    self.reopen()
                    self.assertEqual(self.original(overwrite) is not None, phase == "after")
                    self.assertEqual(len(self.items(product, deleted=True)), int(phase == "after"))
                    written = self.send(overwrite)
                    self.assertEqual(self.original(overwrite), written)
                    self.assertEqual(self.send(overwrite), written)
                    self.assertEqual(
                        self.stored(identity, product)["message"], self.frame(product, "Red")
                    )
                    self.assertEqual(len(self.items(product, deleted=True)), 1)

    def test_abrupt_exit_keeps_attribution_and_original_in_the_same_commit(self):
        self.reopen()
        audit = AttributionStore(self.path.with_name("action-attribution.sqlite3"))
        audit.initialize()
        for product in PRODUCTS:
            for phase in ("before", "after"):
                with self.subTest(product=product, phase=phase):
                    prepared = self.prepare(
                        "create",
                        dict(
                            name=f"{product} attribution",
                            category_id=SAVED_CATEGORY_ID,
                            message=self.frame(product),
                        ),
                        product,
                    )
                    self.child(f"attribution-{phase}", prepared)
                    self.reopen()
                    receipt = self.original(prepared)
                    nonce = prepared["token"]["nonce"]
                    scope = prepared["collection"]
                    if phase == "before":
                        self.assertIsNone(receipt)
                        self.assertIsNone(audit.resolve(scope, "create", nonce))
                        continue
                    self.assertEqual(audit.resolve(scope, "create", nonce), ASSISTANT_ACTOR)
                    identity, revision = receipt["references"][0]
                    self.assertEqual(
                        audit.resolve(scope, "create", f"record:{identity}:{revision}"),
                        ASSISTANT_ACTOR,
                    )
                    before = audit.path.read_bytes()
                    self.assertEqual(self.original(prepared), receipt)
                    self.assertEqual(audit.path.read_bytes(), before)

    def test_edit_keeps_name_category_and_revision_with_the_original_receipt(self):
        self.reopen()
        category = self.send(self.prepare("add_category", {"name": "Edited category"}))[
            "references"
        ][0][0]
        for product in PRODUCTS:
            with self.subTest(product=product):
                identity = self.create(f"{product} before edit", product)
                old = self.stored(identity, product)
                request = self.prepare(
                    "edit",
                    {
                        "identity": identity,
                        "revision": old["revision"],
                        "name": f"{product} after edit",
                        "category_id": category,
                    },
                    product,
                )
                self.child("before", request)
                self.reopen()
                self.assertIsNone(self.original(request))
                self.assertEqual(self.stored(identity, product), old)
                self.child("after", request)
                self.reopen()
                updated = self.stored(identity, product)
                receipt = self.original(request)
                self.assertEqual(receipt["references"], [[identity, updated["revision"]]])
                self.assertNotEqual(updated["revision"], old["revision"])
                self.assertEqual(updated["name"], f"{product} after edit")
                self.assertEqual(updated["category_id"], category)
                self.assertEqual(updated["message"], old["message"])
                self.assertEqual(self.send(request), receipt)

    def test_bulk_delete_restore_and_purge_settle_all_rows_with_one_original(self):
        steps = (
            ("delete_selected", 3),
            ("restore_selected", 0),
            ("delete_selected", 3),
            ("purge_selected", 0),
        )
        # Each step consumes the preceding commit. A failed restore must stop
        # its chain before the next delete, without contaminating the sibling.
        for product in PRODUCTS:
            with self.subTest(product=product):
                self.path = Path(self.directory.name) / product / "library.sqlite3"
                self.reopen()
                identities = [self.create(f"{product} {index}", product) for index in range(3)]
                for step, (command, expected_deleted) in enumerate(steps, start=1):
                    phase = "prepare"
                    try:
                        before = self.items(product, deleted=True)
                        retired_before = self.rotation_retirements()
                        request = self.prepare(
                            command,
                            {
                                "identities": identities,
                                "generation": self.read("policy")["generation"],
                            },
                            product,
                        )
                        phase = "before commit"
                        self.child("before", request)
                        self.reopen()
                        self.assertIsNone(self.original(request))
                        self.assertEqual(self.items(product, deleted=True), before)
                        self.assertEqual(self.rotation_retirements(), retired_before)
                        phase = "after commit"
                        self.child("after", request)
                        self.reopen()
                        receipt = self.original(request)
                        self.assertEqual(receipt["affected"], len(identities))
                        retired = self.rotation_retirements()
                        if command == "delete_selected":
                            self.assertEqual(
                                {source for source, _ in retired[len(retired_before) :]},
                                set(identities),
                            )
                        phase = "receipt replay"
                        self.assertEqual(self.send(request), receipt)
                        self.assertEqual(self.rotation_retirements(), retired)
                        self.assertEqual(len(self.items(product, deleted=True)), expected_deleted)
                    except Exception as error:
                        error.add_note(f"Bulk step {step}, {command}, {phase}")
                        raise
                self.assertFalse(any(row["id"] in identities for row in self.items(product)))

    def rotation_retirements(self):
        with closing(sqlite3.connect(self.path)) as connection:
            return connection.execute(
                "SELECT board,generation FROM rotation_source_retirements ORDER BY sequence"
            ).fetchall()

    def test_category_delete_and_category_recreation_restore_roll_back_together(self):
        self.reopen()
        category = self.send(self.prepare("add_category", {"name": "Crash category"}))[
            "references"
        ][0]
        identities = [self.create(product, product, category[0]) for product in PRODUCTS]
        delete = self.prepare(
            "delete_category",
            {
                "identity": category[0],
                "revision": category[1],
                "disposition": "delete",
                "generation": self.read("policy")["generation"],
            },
        )
        self.child("category-delete", delete)
        self.reopen()
        self.assertIsNone(self.original(delete))
        for product, identity in zip(PRODUCTS, identities, strict=True):
            self.assertFalse(self.stored(identity, product)["trashed"])
        self.send(delete)
        identity = identities[0]
        deleted = self.stored(identity)
        restore = self.prepare("restore", {"identity": identity, "revision": deleted["revision"]})
        self.child("category-restore", restore)
        self.reopen()
        self.assertIsNone(self.original(restore))
        self.assertEqual(self.stored(identity), deleted)
        with self.assertRaises(LibraryError):
            self.read("get_category", identity=category[0])
        self.child("after", restore)
        self.reopen()
        self.assertEqual(self.send(restore), self.original(restore))
        self.assertEqual(self.stored(identity)["category_id"], category[0])
        self.assertFalse(self.stored(identity)["trashed"])

    def test_first_use_preserves_interrupted_file_and_reopens_complete_installation(self):
        for phase in ("initialize-before", "initialize-after"):
            self.path = self.path.parent.parent / phase / "library.sqlite3"
            self.child(phase)
            before = self.path.read_bytes()
            if phase == "initialize-before":
                with self.assertRaises(LibraryStorageError):
                    self.reopen()
                self.assertEqual(self.path.read_bytes(), before)
            else:
                for _ in range(2):
                    self.reopen()
                    for product in PRODUCTS:
                        self.assertEqual(
                            self.read("get", product, identity=COLOR_FIELD)["device_type"], product
                        )

    def test_backup_verifies_committed_wal_receipt_and_refuses_corrupt_or_existing_targets(self):
        self.reopen()
        with closing(sqlite3.connect(self.path, autocommit=True)) as writer:
            self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
            writer.execute("PRAGMA wal_autocheckpoint=0")
            writer.execute("BEGIN")
            writer.execute("SELECT generation FROM collection").fetchone()
            request = self.prepare(
                "create",
                {"name": "WAL", "category_id": SAVED_CATEGORY_ID, "message": self.frame("Note")},
                "Note",
            )
            receipt = self.send(request)
            wal = self.path.with_name("library.sqlite3-wal")
            self.assertGreater(wal.stat().st_size, 32)
            target = self.path.with_name("verified.sqlite3")
            self.repository.backup(target)
            copied = InstallationRepository(target)
            copied.validate_existing()
            self.assertEqual(self.original(request, repository=copied.repository), receipt)
            with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
                self.repository.backup(target)
            writer.execute("COMMIT")
            writer.execute("UPDATE catalog_state SET manifest_sha256=zeroblob(32)")
            invalid = self.path.with_name("not-created.sqlite3")
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                self.repository.backup(invalid)
            self.assertFalse(invalid.exists())

    def test_interrupted_backup_and_deadline_keep_the_source_and_reserved_destinations(self):
        self.reopen()
        before = self.path.read_bytes()
        clock = iter((0.0, 1.0))
        timeout = self.path.with_name("timeout.sqlite3")
        with patch.object(library_database, "time", SimpleNamespace(monotonic=lambda: next(clock))):
            with self.assertRaisesRegex(LibraryStorageError, "backup_incomplete"):
                self.repository.backup(timeout, timeout=0.01)
        self.assertTrue(timeout.exists())
        self.child("backup")
        interrupted = self.path.with_name("interrupted.sqlite3")
        self.assertTrue(interrupted.exists())
        self.assertEqual(self.path.read_bytes(), before)
        for target in (timeout, interrupted, self.path):
            with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
                self.repository.backup(target)
        self.reopen()

    def test_only_hot_journal_recovery_reopens_writable_after_verifying_exact_header(self):
        self.reopen()
        for sqlite_code, pragma, value, failure in (
            (sqlite3.SQLITE_READONLY, None, None, "library_unavailable"),
            (sqlite3.SQLITE_READONLY_ROLLBACK, "application_id", 0, "invalid_library_store"),
            (sqlite3.SQLITE_READONLY_ROLLBACK, "user_version", 6, "unsupported_library_schema"),
        ):
            with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={OPERATION_PRODUCT_VERSION}")
                if pragma is not None:
                    connection.execute(f"PRAGMA {pragma}={value}")
            before = self.path.read_bytes()
            error = sqlite3.OperationalError("synthetic recovery")
            error.sqlite_errorcode = sqlite_code
            with patch.object(self.repository.database, "_connect", side_effect=error) as opened:
                with self.assertRaisesRegex(LibraryStorageError, failure):
                    self.repository.validate_startup()
                opened.assert_called_once_with(readonly=True)
            self.assertEqual(self.path.read_bytes(), before)

    def test_hot_journal_recovery_disallows_application_dml_before_admission(self):
        self.reopen()
        request = self.prepare(
            "create",
            {
                "name": "Crash fixture",
                "category_id": SAVED_CATEGORY_ID,
                "message": self.frame("Flagship"),
            },
        )
        self.child("before", request)
        journal = self.path.with_name("library.sqlite3-journal")
        self.assertGreater(journal.stat().st_size, 512)
        self.assertNotEqual(journal.read_bytes()[:8], bytes(8))

        def invalid_validator(records):
            records.connection.execute("UPDATE collection SET generation=generation+99")

        with patch.object(self.repository, "_validate_records", side_effect=invalid_validator):
            with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                self.repository.validate_startup()
        self.reopen()
        self.assertEqual(self.read("policy")["generation"], request["generation"])
        self.assertIsNone(self.original(request))
        self.assertEqual(self.send(request), self.original(request))

    def test_missing_or_corrupt_installation_is_preserved_and_fails_without_private_paths(self):
        installation = InstallationRepository(self.path)
        with self.assertRaises(LibraryStorageError) as caught:
            installation.validate_existing()
        self.assertNotIn(str(self.path), str(caught.exception))
        self.assertFalse(self.path.parent.exists())
        self.path.parent.mkdir()
        for content in (b"", b"synthetic corrupt store"):
            self.path.write_bytes(content)
            with self.assertRaises(LibraryStorageError):
                installation.validate_startup()
            self.assertEqual(self.path.read_bytes(), content)

    def test_busy_database_reopens_read_only_after_the_writer_releases_its_lock(self):
        self.reopen()
        metadata = self.repository.validate_startup()
        with closing(sqlite3.connect(self.path, autocommit=True)) as writer:
            writer.execute("BEGIN EXCLUSIVE")
            try:
                with self.assertRaisesRegex(LibraryStorageError, "library_unavailable"):
                    self.repository.validate_startup()
            finally:
                writer.execute("ROLLBACK")
        self.assertEqual(self.repository.validate_startup(), metadata)

    def test_failed_first_creation_rolls_back_sqlite_and_is_never_recreated(self):
        with patch.object(
            library_database.LibraryDatabase,
            "_metadata",
            side_effect=LibraryStorageError("synthetic"),
        ):
            with self.assertRaisesRegex(LibraryStorageError, "synthetic"):
                self.reopen()
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (0,))
            self.assertEqual(connection.execute("SELECT name FROM sqlite_schema").fetchall(), [])
        before = self.path.read_bytes()
        with self.assertRaises(LibraryStorageError):
            self.reopen()
        self.assertEqual(self.path.read_bytes(), before)

    def test_default_and_invalid_backup_budgets_fail_without_replacing_any_target(self):
        self.reopen()
        target = self.path.with_name("default-budget.sqlite3")
        clock = iter((0.0, BACKUP_TIMEOUT_SECONDS + 1))
        with patch.object(library_database, "time", SimpleNamespace(monotonic=lambda: next(clock))):
            with self.assertRaisesRegex(LibraryStorageError, "backup_incomplete"):
                self.repository.backup(target)
        self.assertTrue(target.exists())
        invalid = self.path.with_name("invalid-budget.sqlite3")
        for budget in (True, 0, -1, 61, 2**10000, float("nan"), float("inf"), "30"):
            with self.assertRaisesRegex(LibraryStorageError, "invalid_backup_timeout"):
                self.repository.backup(invalid, timeout=budget)
            self.assertFalse(invalid.exists())

    def test_invalid_path_and_event_loop_are_rejected_before_file_access(self):
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_path"):
            InstallationRepository("relative.sqlite3")
        installation = InstallationRepository(self.path)
        with patch.object(asyncio, "get_running_loop", return_value=object()):
            for action in (installation.validate_startup, installation.validate_existing):
                with self.assertRaisesRegex(LibraryStorageError, "blocking_library_call"):
                    action()
        self.assertFalse(self.path.parent.exists())
