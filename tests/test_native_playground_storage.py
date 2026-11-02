"""Role-bound virtual Current/History regression on real disposable SQLite."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_history_repository import capture

from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.history_publication import publish_playground
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.native_playground_storage import access


class NativePlaygroundStorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name) / "content"
        self.installation = InstallationRepository(
            self.directory / "library.sqlite3", connected_fresh=True
        )
        self.installation.validate_startup()
        self.repository = self.installation.repository

    def history(self):
        history = HistoryRepository(self.directory / "history.sqlite3")
        history.create()
        return history

    def test_native_current_requires_existing_policy_and_does_not_open_legacy_content(self):
        before = self.installation.get_playground()
        self.assertEqual(before.revision, 0)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.repository.get_playground()
        message = LogicalMessage(tuple(("A",) * 22 for _ in range(6)))
        current = self.installation.publish_playground(message, 0)
        self.assertEqual((current.message, current.revision), (message, 1))
        with self.assertRaisesRegex(LibraryError, "stale_playground"):
            self.installation.publish_playground(LogicalMessage.blank(), 0)
        self.assertEqual(self.installation.get_playground(), current)
        policy = access(self.repository).authority.store
        policy.change(
            policy.read()["revision"],
            lambda value: value.update(restore_pending=True),
            lambda: None,
        )
        for operation in (
            self.installation.get_playground,
            lambda: self.installation.publish_playground(LogicalMessage.blank(), 1),
        ):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                operation()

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
        self.assertEqual(self.installation.get_playground(), current)
        self.assertEqual(history.validate_startup().revision, 1)

    def test_commit_failure_rolls_back_current_and_history_together(self):
        history, record = self.history(), capture(source="playground")
        with patch.object(
            history, "_before_commit", side_effect=HistoryError("history_unavailable")
        ):
            with self.assertRaises(HistoryError):
                publish_playground(
                    history, self.repository, record, 0, 0, access=access(self.repository)
                )
        self.assertEqual(self.installation.get_playground().revision, 0)
        self.assertEqual(history.validate_startup().revision, 0)

    def test_policy_change_before_commit_rolls_back_both_stores(self):
        history, record = self.history(), capture(source="playground")
        current = access(self.repository)

        def change(_connection):
            current.authority.store.change(current.revision, lambda _value: None, lambda: None)

        with patch.object(history, "_before_commit", side_effect=change):
            with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
                publish_playground(history, self.repository, record, 0, 0, access=current)
        self.assertEqual(self.installation.get_playground().revision, 0)
        self.assertEqual(history.validate_startup().revision, 0)
