"""Verified pair backups with real locks/process exits, never HA or owner data."""

import asyncio
import hashlib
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

from test_history_repository import capture

from custom_components.vestahome import history_backup
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_publication import publish_playground
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_repository import SqliteLibrary
from tools.history_backup_child import PHASE_DESTINATIONS

ROOT = Path(__file__).resolve().parents[1]


def fingerprints(directory, names):
    """Compare only owned synthetic artifacts, never print their private bytes."""
    result = {}
    for name in names:
        with (directory / name).open("rb") as source:
            result[name] = hashlib.file_digest(source, "sha256").hexdigest()
    return result


class BackupCases:
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="vestahome-backup-probe-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        path = self.root / "library.sqlite3"
        if self.catalog:
            selector = InstallationRepository(path)
            selector._create_catalog()
            selector.validate_startup()
            self.library = selector.repository
        else:
            self.library = SqliteLibrary(path)
            self.library.database.create()
        self.history = HistoryInstallation(self.root / "history.sqlite3")
        self.history.initialize()
        self.record = capture(1, source="playground")
        self.current = publish_playground(self.history.repository, self.library, self.record, 0, 0)
        args = ("create", "Private synthetic saved item", SAVED_CATEGORY_ID, self.record.message)
        result = self.library.execute(self.library.prepare(*args), *args)
        self.saved_id = result.references[0][0]
        self.destination = self.root / "backup"

    def backup(self, **kwargs):
        return history_backup.backup(self.history, self.library, self.destination, **kwargs)

    def test_complete_bundle_reopens_both_formats_preserving_saved_and_current(self):
        receipt = self.backup()
        self.assertEqual(history_backup.validate_backup(self.destination), receipt)
        self.assertEqual((receipt.history.revision, receipt.current.revision), (1, 1))
        library = InstallationRepository(self.destination / "library.sqlite3")
        library.validate_startup()
        self.assertEqual(library.catalog_supported, self.catalog)
        self.assertEqual(library.get(self.saved_id).message, self.record.message)
        self.assertEqual(library.get_playground(), self.current)
        history = HistoryInstallation(self.destination / "history.sqlite3")
        history.validate_startup()
        self.assertEqual(history.get(self.record.summary.identity, 1), self.record)
        self.assertEqual(
            set(path.name for path in self.destination.iterdir()),
            {*history_backup.FILES, history_backup.COMPLETE},
        )

    def test_no_existing_destination_is_overwritten(self):
        self.destination.mkdir()
        sentinel = self.destination / "private.txt"
        sentinel.write_bytes(b"synthetic preserved")
        with self.assertRaisesRegex(HistoryError, "history_backup_exists"):
            self.backup()
        self.assertEqual(sentinel.read_bytes(), b"synthetic preserved")
        self.assertEqual(len(list(self.destination.iterdir())), 1)

    def test_history_deletion_and_backup_preserve_current_and_saved(self):
        state, entries = self.history.list_metadata()
        operation = "00000000-0000-0000-0000-000000000991"
        self.history.delete(state.store_id, state.revision, operation, (entries[0].identity,))
        self.assertEqual(self.library.get_playground(), self.current)
        self.assertEqual(self.library.get(self.saved_id).message, self.record.message)
        receipt = self.backup()
        self.assertEqual((receipt.history.revision, receipt.current.revision), (2, 1))
        reopened = HistoryInstallation(self.destination / "history.sqlite3")
        reopened.validate_startup()
        self.assertEqual(reopened.list_metadata()[1], ())
        self.assertEqual(
            reopened.delete(state.store_id, 1, operation, (entries[0].identity,))[1:], (2, 1)
        )

    def test_interrupted_copy_keeps_partial_output_without_complete_record(self):
        with patch.object(history_backup, "_copied", side_effect=OSError("private path")):
            with self.assertRaises(HistoryError):
                self.backup()
        self.assertTrue((self.destination / "library.sqlite3").is_file())
        self.assertFalse((self.destination / history_backup.COMPLETE).exists())
        with self.assertRaisesRegex(HistoryError, "history_backup_incomplete"):
            history_backup.validate_backup(self.destination)
        self.assertEqual(self.library.get_playground(), self.current)
        self.assertEqual(self.history.list_metadata()[0].revision, 1)

    def test_hashes_reject_semantically_valid_metadata_mutation(self):
        self.backup()
        path = self.destination / "history.sqlite3"
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute("UPDATE entries SET target_name='Changed synthetic name'")
        with self.assertRaisesRegex(HistoryError, "history_backup_incomplete"):
            history_backup.validate_backup(self.destination)
        self.assertEqual(self.history.get(self.record.summary.identity, 1), self.record)

    def test_missing_source_registration_never_creates_a_backup(self):
        self.history._marker.unlink()
        with self.assertRaisesRegex(HistoryError, "history_unavailable"):
            self.backup()
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.library.get_playground(), self.current)

    def test_corrupt_completion_and_registration_are_rejected(self):
        self.backup()
        seal = self.destination / history_backup.COMPLETE
        original = seal.read_bytes()
        for content in (b"", b"private" * 1000):
            seal.write_bytes(content)
            with self.assertRaisesRegex(HistoryError, "history_backup_incomplete"):
                history_backup.validate_backup(self.destination)
        seal.write_bytes(original)
        (self.destination / "history.sqlite3.registered").write_bytes(b"invalid")
        with self.assertRaisesRegex(HistoryError, "history_backup_incomplete"):
            history_backup.validate_backup(self.destination)

    def test_snapshot_locks_prevent_external_publication_between_copies(self):
        attempts = []
        record = capture(source="playground")

        def concurrent(_destination, name):
            if name == "library.sqlite3":
                with self.assertRaises(HistoryError):
                    publish_playground(self.history.repository, self.library, record, 1, 1)
                attempts.append(name)

        with patch.object(history_backup, "_copied", side_effect=concurrent):
            receipt = self.backup()
        self.assertEqual(attempts, ["library.sqlite3"])
        self.assertEqual((receipt.history.revision, receipt.current.revision), (1, 1))
        publish_playground(self.history.repository, self.library, record, 1, 1)
        self.assertEqual(history_backup.validate_backup(self.destination), receipt)
        self.assertEqual(self.library.get_playground().revision, 2)

    def test_invalid_path_timeout_and_expired_budget_never_create_output(self):
        for timeout in (True, 0, 61, 1.5, "30"):
            with self.assertRaisesRegex(HistoryError, "invalid_history_backup"):
                self.backup(timeout=timeout)
        with self.assertRaisesRegex(HistoryError, "invalid_history_backup_path"):
            history_backup.backup(self.history, self.library, Path("relative"))
        clock = iter((0, 61))
        with patch.object(history_backup, "time", SimpleNamespace(monotonic=lambda: next(clock))):
            with self.assertRaisesRegex(HistoryError, "history_backup_incomplete"):
                self.backup()
        self.assertFalse(self.destination.exists())
        with patch.object(asyncio, "get_running_loop", return_value=object()):
            with self.assertRaisesRegex(HistoryError, "blocking_history_call"):
                self.backup()

    def test_wal_policy_is_rejected_without_retuning_either_store(self):
        for path in (self.history.repository._path, self.library.database._path):
            with closing(sqlite3.connect(path, autocommit=True)) as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                with self.assertRaisesRegex(HistoryError, "unsafe_history_backup_journal"):
                    self.backup()
                self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("wal",))
                connection.execute("PRAGMA journal_mode=DELETE")
            self.assertFalse(self.destination.exists())

    def test_abrupt_copy_exits_leave_incomplete_bundle_or_verified_pair(self):
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        environment.update(TEMP=str(self.root), TMP=str(self.root))
        sources = fingerprints(self.root, history_backup.FILES)
        preserved = {}
        phases = ("library.sqlite3", "history.sqlite3", "complete")
        self.assertEqual(set(PHASE_DESTINATIONS), set(phases))
        self.assertEqual(len(set(PHASE_DESTINATIONS.values())), len(phases))
        for phase in phases:
            destination = self.root / PHASE_DESTINATIONS[phase]
            self.assertEqual(destination.parent, self.root)
            self.assertFalse(destination.exists())
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    "-W",
                    "error",
                    str(ROOT / "tools/history_backup_child.py"),
                    phase,
                    str(self.root),
                ],
                capture_output=True,
                timeout=20,
                env=environment,
                cwd=ROOT,
            )
            self.assertEqual(result.returncode, 73, result.stderr.decode("utf-8"))
            self.assertEqual((result.stdout, result.stderr), (b"", b""))
            if phase == "complete":
                receipt = history_backup.validate_backup(destination)
                self.assertEqual(receipt.current, self.current)
                self.assertEqual(receipt.history.revision, 1)
                expected = {*history_backup.FILES, history_backup.COMPLETE}
            else:
                with self.assertRaisesRegex(HistoryError, "history_backup_incomplete"):
                    history_backup.validate_backup(destination)
                expected = {"library.sqlite3"}
                if phase == "history.sqlite3":
                    expected.add("history.sqlite3")
            self.assertEqual({path.name for path in destination.iterdir()}, expected)
            # Every phase retains its original destination: no rename, deletion,
            # reuse or transient-lock retry is needed to preserve crash evidence.
            preserved[destination] = fingerprints(destination, expected)
            for previous, hashes in preserved.items():
                self.assertEqual({path.name for path in previous.iterdir()}, set(hashes))
                self.assertEqual(fingerprints(previous, hashes), hashes)
            self.assertEqual(fingerprints(self.root, history_backup.FILES), sources)
            self.assertEqual(self.library.get_playground(), self.current)
            self.assertEqual(self.library.get(self.saved_id).message, self.record.message)
            self.assertEqual(self.history.get(self.record.summary.identity, 1), self.record)


class UserBackupTests(BackupCases, unittest.TestCase):
    catalog = False


class CatalogBackupTests(BackupCases, unittest.TestCase):
    catalog = True
