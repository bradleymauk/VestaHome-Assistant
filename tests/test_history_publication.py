"""Atomic synthetic Current/History publications over both admitted Library schemas."""

import asyncio
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from unittest.mock import patch

from test_catalog_storage import CatalogStorageFixture
from test_history_repository import capture

from custom_components.vestahome.domain.history import HISTORY_LIMIT, HistoryError
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_publication import publish_playground
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary


class HistoryPublicationCases(CatalogStorageFixture):
    def stores(self):
        if self.catalog:
            library = CatalogRepository(self.fresh(), self.text)
        else:
            self.index += 1
            library = SqliteLibrary(self.root / f"user{self.index}.sqlite3")
            library.database.create()
        library.validate_startup()
        history = HistoryRepository(self.root / f"history{self.index}.sqlite3")
        history.create()
        yield history, library

    def test_success_reopen_and_exact_replay_preserve_library_generation(self):
        for history, library in self.stores():
            before = library.validate_startup()
            record = capture(source="playground")
            current = publish_playground(history, library, record, 0, 0)
            self.assertEqual((current.message, current.revision), (record.message, 1))
            self.assertEqual(current.published_utc, record.summary.published_utc)
            self.assertEqual(publish_playground(history, library, record, 0, 0), current)
            self.assertEqual(library.validate_startup(), before)
            self.assertEqual(library.get_playground(), current)
            reopened = HistoryRepository(history._path)
            self.assertEqual(reopened.validate_startup().revision, 1)
            self.assertEqual(reopened.get(record.summary.identity, 1), record)
            history.append(capture(1), PublishStatus.ACKNOWLEDGED, 1)
            self.assertEqual(publish_playground(history, library, record, 0, 0), current)
            self.assertEqual(history.list_metadata()[0].revision, 2)

    def test_precommit_failure_rolls_back_current_append_prune_and_revision(self):
        for history, library in self.stores():
            for revision in range(HISTORY_LIMIT):
                history.append(capture(revision), PublishStatus.ACKNOWLEDGED, revision)
            previous = history.list_metadata(), library.get_playground()
            record = capture(1, source="playground")
            with patch.object(history, "_before_commit", side_effect=OSError("private path")):
                with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                    publish_playground(history, library, record, 0, HISTORY_LIMIT)
            self.assertEqual((history.list_metadata(), library.get_playground()), previous)
            publish_playground(history, library, record, 0, HISTORY_LIMIT)
            self.assertEqual(history.list_metadata()[0].revision, HISTORY_LIMIT + 1)
            self.assertEqual(len(history.list_metadata()[1]), HISTORY_LIMIT)

    def test_lost_reply_reconciles_both_without_advancing_current_twice(self):
        for history, library in self.stores():
            record = capture(source="playground")
            with patch.object(history, "_after_commit", side_effect=OSError("private path")):
                with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                    publish_playground(history, library, record, 0, 0)
            current = publish_playground(history, library, record, 0, 0)
            self.assertEqual(current.revision, 1)
            self.assertEqual(history.list_metadata()[1], (record.summary,))

    def test_stale_current_or_history_rolls_back_both(self):
        for history, library in self.stores():
            previous = history.list_metadata(), library.get_playground()
            for current_revision, history_revision, error, code in (
                (1, 0, LibraryError, "stale_playground"),
                (0, 1, HistoryError, "stale_history"),
            ):
                with self.assertRaisesRegex(error, code):
                    publish_playground(
                        history,
                        library,
                        capture(source="playground"),
                        current_revision,
                        history_revision,
                    )
                self.assertEqual((history.list_metadata(), library.get_playground()), previous)

    def test_reused_capture_and_replay_after_new_current_never_revert(self):
        for history, library in self.stores():
            record = capture(source="playground")
            publish_playground(history, library, record, 0, 0)
            with self.assertRaisesRegex(HistoryError, "history_identity_reused"):
                publish_playground(
                    history, library, replace(record, message=capture(1).message), 0, 0
                )
            second = capture(1, source="playground")
            current = publish_playground(history, library, second, 1, 1)
            with self.assertRaisesRegex(HistoryError, "stale_history_publication"):
                publish_playground(history, library, record, 0, 0)
            self.assertEqual(library.get_playground(), current)
            self.assertEqual(history.list_metadata()[0].revision, 2)

    def test_wal_in_either_file_rejected_without_retuning_or_publication(self):
        for history, library in self.stores():
            for path in (history._path, library.database._path):
                with closing(sqlite3.connect(path, autocommit=True)) as connection:
                    self.assertEqual(
                        connection.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",)
                    )
                    with self.assertRaisesRegex(HistoryError, "unsafe_publication_journal"):
                        publish_playground(history, library, capture(source="playground"), 0, 0)
                    self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("wal",))
                    connection.execute("PRAGMA journal_mode=DELETE")
                self.assertEqual(history.list_metadata()[0].revision, 0)
                self.assertEqual(library.get_playground().revision, 0)

    def test_lock_on_either_file_fails_then_explicit_retry_succeeds(self):
        for history, library in self.stores():
            record = capture(source="playground")
            for path in (history._path, library.database._path):
                with closing(sqlite3.connect(path, autocommit=True)) as blocker:
                    blocker.execute("BEGIN EXCLUSIVE")
                    with self.assertRaises((HistoryError, LibraryStorageError)):
                        publish_playground(history, library, record, 0, 0)
                    blocker.execute("ROLLBACK")
                library.validate_startup()
                self.assertEqual(history.list_metadata()[0].revision, 0)
                self.assertEqual(library.get_playground().revision, 0)
            self.assertEqual(publish_playground(history, library, record, 0, 0).revision, 1)

    def test_identity_change_between_admission_and_attach_is_rejected(self):
        for history, library in self.stores():
            validate = library.validate_startup

            def replaced(validate=validate, library=library):
                metadata = validate()
                with closing(
                    sqlite3.connect(library.database._path, autocommit=True)
                ) as connection:
                    connection.execute("UPDATE collection SET generation=generation+1")
                return metadata

            with patch.object(library, "validate_startup", side_effect=replaced):
                with self.assertRaisesRegex(HistoryError, "history_library_changed"):
                    publish_playground(history, library, capture(source="playground"), 0, 0)
            self.assertEqual(history.list_metadata()[0].revision, 0)
            self.assertEqual(library.get_playground().revision, 0)

    def test_invalid_input_and_unadmitted_history_have_no_write(self):
        for history, library in self.stores():
            for record, current_revision, history_revision in (
                (capture(), 0, 0),
                (capture(source="playground"), True, 0),
                (capture(source="playground"), 0, -1),
            ):
                with self.assertRaisesRegex(HistoryError, "invalid_history_publication"):
                    publish_playground(history, library, record, current_revision, history_revision)
            with self.assertRaisesRegex(HistoryError, "history_not_admitted"):
                publish_playground(
                    HistoryRepository(history._path),
                    library,
                    capture(source="playground"),
                    0,
                    0,
                )
            with patch.object(asyncio, "get_running_loop", return_value=object()):
                with self.assertRaisesRegex(HistoryError, "blocking_history_call"):
                    publish_playground(history, library, capture(source="playground"), 0, 0)
            self.assertEqual(history.list_metadata()[0].revision, 0)
            self.assertEqual(library.get_playground().revision, 0)

    def test_missing_or_foreign_library_is_never_created_or_reset(self):
        for history, library in self.stores():
            path = library.database._path
            path.unlink()
            with self.assertRaises(HistoryError):
                publish_playground(history, library, capture(source="playground"), 0, 0)
            self.assertFalse(path.exists())
            path.write_bytes(b"private synthetic foreign file")
            with self.assertRaises(LibraryStorageError):
                publish_playground(history, library, capture(source="playground"), 0, 0)
            self.assertEqual(path.read_bytes(), b"private synthetic foreign file")
            self.assertEqual(history.list_metadata()[0].revision, 0)

    def test_history_replacement_rejected_without_touching_current(self):
        for history, library in self.stores():
            other = HistoryRepository(self.root / f"replacement{self.index}.sqlite3")
            other.create()
            history._path.write_bytes(other._path.read_bytes())
            with self.assertRaisesRegex(HistoryError, "history_store_changed"):
                publish_playground(history, library, capture(source="playground"), 0, 0)
            self.assertEqual(library.get_playground().revision, 0)
            replacement = HistoryRepository(history._path)
            self.assertEqual(replacement.validate_startup().revision, 0)


class UserHistoryPublicationTests(HistoryPublicationCases, unittest.TestCase):
    catalog = False


class CatalogHistoryPublicationTests(HistoryPublicationCases, unittest.TestCase):
    catalog = True
