"""Role-bound virtual Current/History regression on real disposable SQLite."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from test_history_repository import capture

from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.history_publication import publish_playground
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_service import _get_playground, _publish_playground_current
from custom_components.vestahome.native_playground_authority import access
from custom_components.vestahome.virtual_board_current import read_flagship


class NativePlaygroundStorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / "content"
        self.installation = InstallationRepository.for_catalog_fixture(
            self.directory / "library.sqlite3"
        )
        self.installation.validate_startup()
        self.repository = self.installation.repository

    def history(self):
        history = HistoryRepository(self.directory / "publication.sqlite3")
        history.create()
        return history

    def test_native_current_requires_history_and_existing_policy(self):
        history = HistoryInstallation(self.directory / "publication.sqlite3")
        message = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))
        with self.assertRaisesRegex(HistoryError, "history_not_configured"):
            _get_playground(self.installation, None)
        with self.assertRaisesRegex(HistoryError, "history_not_configured"):
            _publish_playground_current(self.installation, None, message, 0)
        self.assertEqual(_get_playground(self.installation, history).revision, 0)
        self.assertFalse((self.directory / "publication.sqlite3").exists())
        current = _publish_playground_current(self.installation, history, message, 0)
        self.assertEqual((current.message, current.revision), (message, 1))
        self.assertEqual(_get_playground(self.installation, history), current)
        self.assertEqual(history.list_metadata()[1], ())
        with closing(sqlite3.connect(self.repository.database._path)) as library:
            self.assertIsNone(
                library.execute("SELECT name FROM sqlite_schema WHERE name='playground'").fetchone()
            )
        policy = access(self.repository).authority.store
        policy.change(
            policy.read()["revision"],
            lambda value: value.update(restore_pending=True),
            lambda: None,
        )
        for operation in (
            lambda: _get_playground(self.installation, history),
            lambda: _publish_playground_current(self.installation, history, message, 1),
        ):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                operation()
        self.assertEqual(history.get_playground(), current)

    def test_atomic_native_history_requires_authority_and_exact_replay_is_read_only(self):
        history, record = self.history(), capture(source="playground")
        with self.assertRaises(HistoryError):
            publish_playground(history, self.repository, record, 0, 0)
        current = publish_playground(
            history, self.repository, record, 0, 0, access=access(self.repository)
        )
        repeated = publish_playground(
            history, self.repository, record, 0, 0, access=access(self.repository)
        )
        self.assertEqual(current, repeated)
        self.assertEqual(history._run(read_flagship), current)
        self.assertEqual(history.validate_startup().revision, 1)

    def test_current_only_rollback_and_lost_reply_leave_library_unchanged(self):
        path = self.directory / "publication.sqlite3"
        history = HistoryInstallation(path)
        history.initialize()
        library_path = self.repository.database._path
        catalog_before = library_path.read_bytes()
        message = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))
        with patch.object(
            history.repository, "_before_commit", side_effect=HistoryError("history_unavailable")
        ):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                _publish_playground_current(self.installation, history, message, 0)
        self.assertEqual(_get_playground(self.installation, history).revision, 0)

        with patch.object(history.repository, "_after_commit", side_effect=OSError):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                _publish_playground_current(self.installation, history, message, 0)
        reopened = HistoryInstallation(path)
        current = _get_playground(self.installation, reopened)
        self.assertEqual((current.message, current.revision), (message, 1))
        with self.assertRaisesRegex(LibraryError, "stale_playground"):
            _publish_playground_current(self.installation, reopened, message, 0)
        self.assertEqual(_get_playground(self.installation, reopened), current)
        self.assertEqual(reopened.list_metadata()[1], ())
        self.assertEqual(library_path.read_bytes(), catalog_before)

    def test_registered_current_rejects_corrupt_frame_on_reopen(self):
        path = self.directory / "publication.sqlite3"
        message = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))
        _publish_playground_current(self.installation, HistoryInstallation(path), message, 0)
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            connection.execute(
                "UPDATE virtual_board_current SET frame_hash=? WHERE product='Flagship'",
                ("0" * 64,),
            )
        before = path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
            _get_playground(self.installation, HistoryInstallation(path))
        self.assertEqual(path.read_bytes(), before)

    def test_commit_failure_rolls_back_current_and_history_together(self):
        history, record = self.history(), capture(source="playground")
        with patch.object(
            history, "_before_commit", side_effect=HistoryError("history_unavailable")
        ):
            with self.assertRaises(HistoryError):
                publish_playground(
                    history, self.repository, record, 0, 0, access=access(self.repository)
                )
        self.assertEqual(history._run(read_flagship).revision, 0)
        self.assertEqual(history.validate_startup().revision, 0)

    def test_policy_change_before_commit_rolls_back_both_stores(self):
        history, record = self.history(), capture(source="playground")
        current = access(self.repository)

        def change(_connection):
            current.authority.store.change(current.revision, lambda _value: None, lambda: None)

        with patch.object(history, "_before_commit", side_effect=change):
            with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
                publish_playground(history, self.repository, record, 0, 0, access=current)
        self.assertEqual(history._run(read_flagship).revision, 0)
        self.assertEqual(history.validate_startup().revision, 0)
