"""Conservative first use and actual process-exit recovery, never owner data."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from test_history_repository import capture

from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_repository import TYPED_HISTORY_VERSION, HistoryRepository
from custom_components.vestahome.history_wire import dispatch
from custom_components.vestahome.library_installation import InstallationRepository

ROOT = Path(__file__).resolve().parents[1]


class HistoryInstallationTests(unittest.TestCase):
    def test_capture_never_replaces_partial_or_corrupt_existing_storage(self):
        for database, marker in ((True, False), (False, True), (True, True)):
            with self.subTest(database=database, marker=marker):
                directory = self.root / f"partial-{database}-{marker}"
                directory.mkdir()
                owner = HistoryInstallation(directory / "publication.sqlite3")
                if database:
                    owner._store._path.write_bytes(b"Existing private database")
                if marker:
                    owner._marker.write_bytes(b"Existing private registration")
                before = {path.name: path.read_bytes() for path in directory.iterdir()}
                with self.assertRaises(HistoryError):
                    owner.prepare_capture()
                with self.assertRaises(HistoryError):
                    owner.get_playground()
                self.assertEqual(
                    {path.name: path.read_bytes() for path in directory.iterdir()}, before
                )

    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="vestahome-history-crash-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "publication.sqlite3"
        self.owner = HistoryInstallation(self.path)

    def child(self, phase):
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=str(self.root), TMP=str(self.root))
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                "-B",
                "-W",
                "error",
                str(ROOT / "tools/history_crash_child.py"),
                phase,
                str(self.root),
            ],
            capture_output=True,
            timeout=20,
            cwd=ROOT,
            env=environment,
        )
        self.assertEqual(result.returncode, 73, result.stderr.decode("utf-8"))
        self.assertEqual((result.stdout, result.stderr), (b"", b""))

    def test_explicit_first_use_binds_store_and_reopens_without_reset(self):
        with self.assertRaisesRegex(HistoryError, "history_unavailable"):
            self.owner.validate_startup()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.owner.get_playground().revision, 0)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.owner._marker.exists())
        state = self.owner.initialize()
        self.assertEqual(state.schema_version, TYPED_HISTORY_VERSION)
        self.assertEqual(self.owner._marker.name, "publication.sqlite3.registered")
        self.assertEqual(
            self.owner._marker.read_bytes(),
            f"VestaHome Publication 1\n{state.store_id}\n".encode("ascii"),
        )
        record = capture()
        self.owner.append(record, PublishStatus.ACKNOWLEDGED, 0)
        reopened = HistoryInstallation(self.path)
        self.assertEqual(reopened.validate_startup().store_id, state.store_id)
        self.assertEqual(reopened.get(record.summary.identity, 1), record)
        with self.assertRaisesRegex(HistoryError, "history_already_exists"):
            reopened.initialize()

    def test_registered_missing_database_cannot_be_recreated(self):
        self.owner.initialize()
        marker = self.owner._marker.read_bytes()
        self.path.unlink()
        with self.assertRaisesRegex(HistoryError, "history_unavailable"):
            self.owner.validate_startup()
        with self.assertRaisesRegex(HistoryError, "history_registration_exists"):
            self.owner.initialize()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.owner._marker.read_bytes(), marker)

    def test_missing_or_corrupt_marker_never_adopts_existing_store(self):
        self.owner.initialize()
        before = self.path.read_bytes()
        for contents in (
            b"",
            b"private" * 1000,
            b"VestaHome Publication 1\n" + b"X" * 36 + b"\n",
        ):
            self.owner._marker.write_bytes(contents)
            with self.assertRaisesRegex(HistoryError, "invalid_history_registration"):
                self.owner.validate_startup()
            self.assertEqual(self.path.read_bytes(), before)
            with self.assertRaisesRegex(HistoryError, "history_not_admitted"):
                self.owner.list_metadata()
        self.owner._marker.unlink()
        with self.assertRaisesRegex(HistoryError, "history_unavailable"):
            self.owner.validate_startup()
        with self.assertRaisesRegex(HistoryError, "history_already_exists"):
            self.owner.initialize()

    def test_registration_rejects_replaced_store_across_restarts(self):
        self.owner.initialize()
        other = HistoryRepository(self.root / "other.sqlite3")
        other.create()
        self.path.write_bytes(other._path.read_bytes())
        before = self.path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "history_store_changed"):
            HistoryInstallation(self.path).validate_startup()
        self.assertEqual(self.path.read_bytes(), before)

    def test_mismatched_marker_prefix_never_admits_the_database(self):
        state = self.owner.initialize()
        before = self.path.read_bytes()
        foreign = f"Other Registration 1\n{state.store_id}\n".encode("ascii")
        self.owner._marker.write_bytes(foreign)
        with self.assertRaisesRegex(HistoryError, "invalid_history_registration"):
            HistoryInstallation(self.path).validate_startup()
        self.assertEqual(self.owner._marker.read_bytes(), foreign)
        self.assertEqual(self.path.read_bytes(), before)

    def test_failed_initialization_preserves_partial_registration_for_recovery(self):
        with patch.object(self.owner, "_before_initialize", side_effect=OSError("private path")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.owner.initialize()
        self.assertTrue(self.owner._marker.is_file())
        self.assertFalse(self.path.exists())
        with self.assertRaisesRegex(HistoryError, "history_registration_exists"):
            self.owner.initialize()

    def test_recovery_guard_rejects_foreign_future_or_short_headers_unchanged(self):
        self.owner.initialize()
        original = self.path.read_bytes()
        variants = [b"private"]
        for offset, value in ((68, 1), (60, 1), (60, 2), (60, 3), (60, 4), (60, 5), (60, 999)):
            content = bytearray(original)
            content[offset : offset + 4] = value.to_bytes(4, "big")
            variants.append(bytes(content))
        for value in variants:
            self.path.write_bytes(value)
            with self.assertRaises(HistoryError):
                self.owner._store._admit_recovery()
            self.assertEqual(self.path.read_bytes(), value)

    def test_installed_old_schema_rejects_before_semantic_reads_or_native_rollback(self):
        self.owner.initialize()
        marker = self.owner._marker.read_bytes()
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("PRAGMA user_version=3")
        before = self.path.read_bytes()
        with patch.object(self.owner._store, "_summaries", side_effect=AssertionError):
            with self.assertRaisesRegex(HistoryError, "unsupported_history_schema"):
                self.owner.list_metadata()
            with self.assertRaisesRegex(HistoryError, "unsupported_history_schema"):
                self.owner.validate_startup()
        error = sqlite3.OperationalError("synthetic hot journal")
        error.sqlite_errorcode = sqlite3.SQLITE_READONLY_ROLLBACK
        with patch.object(self.owner._store, "_startup", side_effect=error) as startup:
            with self.assertRaisesRegex(HistoryError, "unsupported_history_schema"):
                self.owner.validate_startup()
        startup.assert_called_once_with()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.owner._marker.read_bytes(), marker)

    def test_installed_history_wire_refuses_upgrade_without_a_write(self):
        state = self.owner.initialize()
        payload = json.dumps(
            {"op": "upgrade", "confirm": True, "revision": "0", "store_id": state.store_id}
        )
        before = self.path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "invalid_history_request"):
            dispatch(self.owner, payload, before_commit=lambda: self.fail("Unexpected write"))
        self.assertEqual(self.path.read_bytes(), before)

    def test_other_readonly_failures_never_open_writable_recovery(self):
        self.owner.initialize()
        error = sqlite3.OperationalError("private synthetic error")
        error.sqlite_errorcode = sqlite3.SQLITE_READONLY
        with patch.object(self.owner._store, "_startup", side_effect=error) as startup:
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.owner.validate_startup()
        startup.assert_called_once_with()

    def test_first_use_abrupt_exits_preserve_partial_or_complete_registration(self):
        for phase in ("initialize-reserve", "initialize-database", "initialize-complete"):
            with self.subTest(phase=phase):
                with tempfile.TemporaryDirectory(prefix="vestahome-history-crash-") as directory:
                    previous, self.root = self.root, Path(directory)
                    try:
                        self.child(phase)
                        path = self.root / "publication.sqlite3"
                        owner = HistoryInstallation(path)
                        if phase == "initialize-complete":
                            self.assertEqual(owner.validate_startup().revision, 0)
                        else:
                            with self.assertRaises(HistoryError):
                                owner.validate_startup()
                            with self.assertRaises(HistoryError):
                                owner.initialize()
                        self.assertTrue(owner._marker.exists())
                    finally:
                        self.root = previous

    def test_delete_abrupt_exits_recover_complete_generations(self):
        for phase in ("delete-before", "delete-after"):
            with (
                self.subTest(phase=phase),
                tempfile.TemporaryDirectory(prefix="vestahome-history-crash-") as name,
            ):
                previous, self.root = self.root, Path(name)
                try:
                    path = self.root / "publication.sqlite3"
                    owner = HistoryInstallation(path)
                    state = owner.initialize()
                    record = capture()
                    owner.append(record, PublishStatus.ACKNOWLEDGED, 0)
                    original = owner._marker.read_bytes()
                    self.child(phase)
                    reopened = HistoryInstallation(path)
                    admitted = reopened.validate_startup()
                    committed = phase.endswith("after")
                    self.assertEqual(admitted.revision, 2 if committed else 1)
                    self.assertEqual(admitted.store_id, state.store_id)
                    self.assertEqual(reopened._marker.read_bytes(), original)
                    if phase.startswith("delete"):
                        self.assertEqual(len(reopened.list_metadata()[1]), 0 if committed else 1)
                        replay = reopened.delete(
                            state.store_id,
                            1,
                            "00000000-0000-0000-0000-000000000998",
                            (record.summary.identity,),
                        )
                        self.assertEqual(replay[1:], (2, 1))
                finally:
                    self.root = previous

    def test_atomic_abrupt_exits_recover_both_files_in_either_admission_order(self):
        for phase in ("history", "current", "before", "after"):
            for history_first in (False, True):
                with (
                    self.subTest(phase=phase, history_first=history_first),
                    tempfile.TemporaryDirectory(prefix="vestahome-history-crash-") as name,
                ):
                    previous, self.root = self.root, Path(name)
                    try:
                        self.atomic_exit(phase, history_first)
                    finally:
                        self.root = previous

    def atomic_exit(self, phase, history_first):
        library_path = self.root / "library.sqlite3"
        library = InstallationRepository(library_path)
        library._create_catalog()
        owner = HistoryInstallation(self.root / "publication.sqlite3")
        owner.initialize()
        for revision in range(30):
            owner.append(capture(revision), PublishStatus.ACKNOWLEDGED, revision)
        prior = owner.list_metadata()
        self.child(phase)
        if phase in ("history", "before"):
            journal = owner._store._path.with_name("publication.sqlite3-journal")
            self.assertTrue(journal.is_file())
            self.assertGreater(journal.stat().st_size, 512)
        reopened = HistoryInstallation(owner._store._path)
        library = InstallationRepository(library_path)
        with patch.object(
            reopened._store, "_admit_recovery", wraps=reopened._store._admit_recovery
        ) as recovery:
            if history_first:
                reopened.validate_startup()
                library.validate_startup()
            else:
                library.validate_startup()
                reopened.validate_startup()
            if phase != "current":
                self.assertEqual(recovery.call_count, 0 if phase == "after" else 1)
        state, summaries = reopened.list_metadata()
        current = reopened.get_playground()
        if phase == "after":
            self.assertEqual((state.revision, current.revision), (31, 1))
            self.assertEqual(len(summaries), 30)
            self.assertEqual(summaries[0].identity, "00000000-0000-0000-0000-000000000999")
            self.assertEqual(reopened.get(summaries[0].identity, 31).message, current.message)
        else:
            self.assertEqual((state, summaries), prior)
            self.assertEqual(current.revision, 0)
        # Repeated startup must not change the recovered identity or revision.
        self.assertEqual(reopened.validate_startup(), state)
        with closing(sqlite3.connect(library_path, autocommit=True)) as connection:
            self.assertEqual(
                connection.execute("SELECT generation FROM collection").fetchone(), (0,)
            )
