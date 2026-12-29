"""Atomic Current and History qualification on a fresh installed schema."""

import asyncio
import sqlite3
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from test_history_repository import capture

from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.domain.history import HISTORY_LIMIT, HistoryError
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_publication import publish_playground
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.native_playground_authority import access
from custom_components.vestahome.virtual_board_current import read_flagship


class HistoryPublicationTests(unittest.TestCase):
    def stores(self):
        directory = Path(
            self.enterContext(TemporaryDirectory(prefix="vestahome-history-publication-"))
        )
        installation = InstallationRepository(directory / "content" / "library.sqlite3")
        installation.validate_startup()
        history = HistoryRepository(installation.database._path.with_name("publication.sqlite3"))
        history.create()
        return history, installation.repository

    @staticmethod
    def publish(history, library, record, current_revision, history_revision, **options):
        return publish_playground(
            history,
            library,
            record,
            current_revision,
            history_revision,
            access=access(library),
            **options,
        )

    def test_success_reopen_and_exact_replay_preserve_library_generation(self):
        history, library = self.stores()
        before = library.validate_startup()
        record = capture(source="playground")
        current = self.publish(history, library, record, 0, 0)
        self.assertEqual((current.message, current.revision), (record.message, 1))
        self.assertEqual(current.published_utc, record.summary.published_utc)
        self.assertEqual(self.publish(history, library, record, 0, 0), current)
        self.assertEqual(library.validate_startup(), before)
        self.assertEqual(history._run(read_flagship), current)
        reopened = HistoryRepository(history._path)
        self.assertEqual(reopened.validate_startup().revision, 1)
        self.assertEqual(reopened.get(record.summary.identity, 1), record)
        history.append(capture(1), PublishStatus.ACKNOWLEDGED, 1)
        self.assertEqual(self.publish(history, library, record, 0, 0), current)
        self.assertEqual(history.list_metadata()[0].revision, 2)

    def test_precommit_failure_rolls_back_current_append_prune_and_revision(self):
        history, library = self.stores()
        for revision in range(HISTORY_LIMIT):
            history.append(capture(revision), PublishStatus.ACKNOWLEDGED, revision)
        previous = history.list_metadata(), history._run(read_flagship)
        record = capture(1, source="playground")
        with patch.object(history, "_before_commit", side_effect=OSError("private path")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.publish(history, library, record, 0, HISTORY_LIMIT)
        self.assertEqual((history.list_metadata(), history._run(read_flagship)), previous)
        self.publish(history, library, record, 0, HISTORY_LIMIT)
        self.assertEqual(history.list_metadata()[0].revision, HISTORY_LIMIT + 1)
        self.assertEqual(len(history.list_metadata()[1]), HISTORY_LIMIT)

    def test_lost_reply_reconciles_both_without_advancing_current_twice(self):
        history, library = self.stores()
        record = capture(source="playground")
        with patch.object(history, "_after_commit", side_effect=OSError("private path")):
            with self.assertRaisesRegex(HistoryError, "history_unavailable"):
                self.publish(history, library, record, 0, 0)
        current = self.publish(history, library, record, 0, 0)
        self.assertEqual(current.revision, 1)
        self.assertEqual(history.list_metadata()[1], (record.summary,))

    def test_stale_current_or_history_rolls_back_both(self):
        history, library = self.stores()
        previous = history.list_metadata(), history._run(read_flagship)
        for current_revision, history_revision, error, code in (
            (1, 0, LibraryError, "stale_playground"),
            (0, 1, HistoryError, "stale_history"),
        ):
            with self.assertRaisesRegex(error, code):
                self.publish(
                    history,
                    library,
                    capture(source="playground"),
                    current_revision,
                    history_revision,
                )
            self.assertEqual((history.list_metadata(), history._run(read_flagship)), previous)

    def test_reused_capture_and_replay_after_new_current_never_revert(self):
        history, library = self.stores()
        record = capture(source="playground")
        self.publish(history, library, record, 0, 0)
        with self.assertRaisesRegex(HistoryError, "history_identity_reused"):
            self.publish(history, library, replace(record, message=capture(1).message), 0, 0)
        second = capture(1, source="playground")
        current = self.publish(history, library, second, 1, 1)
        with self.assertRaisesRegex(HistoryError, "stale_history_publication"):
            self.publish(history, library, record, 0, 0)
        self.assertEqual(history._run(read_flagship), current)
        self.assertEqual(history.list_metadata()[0].revision, 2)

    def test_wal_in_either_file_rejected_without_retuning_or_publication(self):
        history, library = self.stores()
        for path, diagnostic in (
            (history._path, "invalid_history_store"),
            (library.database._path, "unsafe_publication_journal"),
        ):
            with closing(sqlite3.connect(path, autocommit=True)) as connection:
                self.assertEqual(connection.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
                with self.assertRaisesRegex(HistoryError, diagnostic):
                    self.publish(history, library, capture(source="playground"), 0, 0)
                self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("wal",))
                connection.execute("PRAGMA journal_mode=DELETE")
            self.assertEqual(history.list_metadata()[0].revision, 0)
            self.assertEqual(history._run(read_flagship).revision, 0)

    def test_lock_on_either_file_fails_then_explicit_retry_succeeds(self):
        history, library = self.stores()
        record = capture(source="playground")
        for path in (history._path, library.database._path):
            with closing(sqlite3.connect(path, autocommit=True)) as blocker:
                blocker.execute("BEGIN EXCLUSIVE")
                with self.assertRaises((HistoryError, LibraryStorageError)):
                    self.publish(history, library, record, 0, 0)
                blocker.execute("ROLLBACK")
            library.validate_startup()
            self.assertEqual(history.list_metadata()[0].revision, 0)
            self.assertEqual(history._run(read_flagship).revision, 0)
        self.assertEqual(self.publish(history, library, record, 0, 0).revision, 1)

    def test_identity_change_between_admission_and_attach_is_rejected(self):
        history, library = self.stores()
        validate = library.validate_publication

        def replaced(validate=validate, library=library):
            metadata = validate()
            with closing(sqlite3.connect(library.database._path, autocommit=True)) as connection:
                connection.execute("UPDATE collection SET generation=generation+1")
            return metadata

        with patch.object(library, "validate_publication", side_effect=replaced):
            with self.assertRaisesRegex(HistoryError, "history_library_changed"):
                self.publish(history, library, capture(source="playground"), 0, 0)
        self.assertEqual(history.list_metadata()[0].revision, 0)
        self.assertEqual(history._run(read_flagship).revision, 0)

    def test_held_publication_admission_preserves_concurrent_binding_and_checks_metadata_once(self):
        history, library = self.stores()
        owner = library.validate_startup().collection_id
        record = capture(source="playground")
        entered, release = threading.Event(), threading.Event()
        validate = library._validate_records
        statements = []
        connect = library.database._connect

        def trace(*args, **kwargs):
            connection = connect(*args, **kwargs)
            if threading.current_thread() is not reader:
                connection.set_trace_callback(statements.append)
            return connection

        def hold(records):
            entered.set()
            self.assertTrue(release.wait(5))
            return validate(records)

        reader = threading.current_thread()
        with (
            ThreadPoolExecutor(max_workers=1) as worker,
            patch.object(library.database, "_connect", side_effect=trace),
            patch.object(library, "_validate_records", side_effect=hold),
        ):
            for _ in range(2):
                entered.clear()
                release.clear()
                statements.clear()
                pending = worker.submit(self.publish, history, library, record, 0, 0)
                try:
                    self.assertTrue(entered.wait(5))
                    self.assertEqual(library.require_collection(access(library), owner), owner)
                finally:
                    release.set()
                self.assertEqual(pending.result().revision, 1)
                self.assertEqual(
                    sum("FROM collection c LEFT JOIN categories" in sql for sql in statements), 1
                )
                self.assertIn("PRAGMA quick_check(1)", statements)
        self.assertEqual(history.list_metadata()[0].revision, 1)

    def test_exact_replay_rejects_same_generation_corruption_even_with_clean_sqlite_checks(self):
        history, library = self.stores()
        record = capture(source="playground")
        current = self.publish(history, library, record, 0, 0)
        path = library.database._path
        with closing(sqlite3.connect(path, autocommit=True)) as connection:
            metadata = library.database._metadata(
                connection, expected_version=library.schema_version
            )
            connection.execute("UPDATE categories SET name_key=x'00' WHERE name='Saved'")
            self.assertEqual(
                library.database._metadata(connection, expected_version=library.schema_version),
                metadata,
            )
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.publish(history, library, record, 0, 0)
        self.assertEqual(history._run(read_flagship), current)
        self.assertEqual(history.list_metadata()[0].revision, 1)

    def test_replay_rejects_another_valid_collection_then_accepts_verified_backup(self):
        history, library = self.stores()
        path = library.database._path
        backup = path.with_name("verified.sqlite3")
        expected = library.backup(backup)
        record = capture(source="playground")
        current = self.publish(history, library, record, 0, 0)
        other = InstallationRepository(path.parent.parent / "other" / path.name)
        self.assertNotEqual(other.validate_startup().collection_id, expected.collection_id)
        path.write_bytes(other.database._path.read_bytes())
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            self.publish(history, library, record, 0, 0)
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            library.validate_startup()
        path.write_bytes(backup.read_bytes())
        with self.assertRaisesRegex(LibraryStorageError, "catalog_startup_required"):
            self.publish(history, library, record, 0, 0)
        self.assertEqual(library.validate_startup(), expected)
        self.assertEqual(self.publish(history, library, record, 0, 0), current)
        self.assertEqual(history.list_metadata()[0].revision, 1)

    def test_invalid_input_and_unadmitted_history_have_no_write(self):
        history, library = self.stores()
        for record, current_revision, history_revision in (
            (capture(), 0, 0),
            (capture(source="playground"), True, 0),
            (capture(source="playground"), 0, -1),
        ):
            with self.assertRaisesRegex(HistoryError, "invalid_history_publication"):
                self.publish(history, library, record, current_revision, history_revision)
        with self.assertRaisesRegex(HistoryError, "history_not_admitted"):
            self.publish(
                HistoryRepository(history._path),
                library,
                capture(source="playground"),
                0,
                0,
            )
        authority = access(library)
        with patch.object(asyncio, "get_running_loop", return_value=object()):
            with self.assertRaisesRegex(HistoryError, "blocking_history_call"):
                publish_playground(
                    history, library, capture(source="playground"), 0, 0, access=authority
                )
        self.assertEqual(history.list_metadata()[0].revision, 0)
        self.assertEqual(history._run(read_flagship).revision, 0)

    def test_missing_or_foreign_library_is_never_created_or_reset(self):
        history, library = self.stores()
        path = library.database._path
        path.unlink()
        with self.assertRaises(HistoryError):
            self.publish(history, library, capture(source="playground"), 0, 0)
        self.assertFalse(path.exists())
        path.write_bytes(b"private synthetic foreign file")
        with self.assertRaises(LibraryStorageError):
            self.publish(history, library, capture(source="playground"), 0, 0)
        self.assertEqual(path.read_bytes(), b"private synthetic foreign file")
        self.assertEqual(history.list_metadata()[0].revision, 0)

    def test_history_replacement_rejected_without_touching_current(self):
        history, library = self.stores()
        other = HistoryRepository(history._path.with_name("replacement.sqlite3"))
        other.create()
        history._path.write_bytes(other._path.read_bytes())
        with self.assertRaisesRegex(HistoryError, "history_store_changed"):
            self.publish(history, library, capture(source="playground"), 0, 0)
        replacement = HistoryRepository(history._path)
        self.assertEqual(replacement.validate_startup().revision, 0)
        self.assertEqual(replacement._run(read_flagship).revision, 0)

    def test_attribution_commits_with_current_and_history_and_replay_preserves_it(self):
        history, library = self.stores()
        state, _ = history.list_metadata()
        audit = AttributionStore(history._path.with_name("action-attribution.sqlite3"))
        record = replace(capture(source="playground"), actor_id="creator")
        with patch.object(history, "_before_commit", side_effect=OSError("synthetic")):
            with self.assertRaises(HistoryError):
                self.publish(history, library, record, 0, 0, attribution=audit)
        self.assertEqual(history._run(read_flagship).revision, 0)
        self.assertEqual(history.list_metadata()[0], state)
        self.assertIsNone(audit.resolve(state.store_id, "publish", record.summary.identity))
        self.publish(history, library, record, 0, 0, attribution=audit)
        with patch.object(audit, "write", side_effect=AssertionError("original wrote attribution")):
            self.publish(history, library, record, 0, 0, attribution=audit)
        self.assertEqual(
            audit.resolve(state.store_id, "publish", record.summary.identity), "creator"
        )
        self.assertEqual(history._run(read_flagship).revision, 1)

    def test_unbound_library_owner_cannot_enter_publication(self):
        history, library = self.stores()
        owner = SimpleNamespace(database=library.database)
        before = library.database._path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "invalid_history_publication"):
            publish_playground(
                history, owner, capture(source="playground"), 0, 0, access=access(library)
            )
        self.assertEqual(library.database._path.read_bytes(), before)
        self.assertEqual(history._run(read_flagship).revision, 0)
        self.assertEqual(history.list_metadata()[1], ())
