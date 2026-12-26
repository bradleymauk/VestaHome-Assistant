"""Fresh History admission, using only disposable content and receipt files."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_repository import HistoryRepository
from tests.test_history_repository import capture


class HistoryListWorkTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="vestahome-history-work-")
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "publication.sqlite3"
        self.store = HistoryRepository(self.path)
        self.store.create()

    def test_list_returns_once_admitted_rows_and_next_call_is_fresh(self):
        first = capture()
        state = self.store.append(first, PublishStatus.ACKNOWLEDGED, 0)
        with patch.object(self.store, "_summaries", wraps=self.store._summaries) as admitted:
            self.assertEqual(self.store.list_metadata(), (state, (first.summary,)))
            self.assertEqual(admitted.call_count, 1)
        second = capture(1)
        state = self.store.append(second, PublishStatus.ACKNOWLEDGED, state.revision)
        with patch.object(self.store, "_summaries", wraps=self.store._summaries) as admitted:
            actual, rows = self.store.list_metadata()
            self.assertEqual(actual, state)
            self.assertEqual(
                {row.identity for row in rows}, {first.summary.identity, second.summary.identity}
            )
            self.assertEqual(admitted.call_count, 1)

    def test_list_still_verifies_integrity_each_time_without_repair(self):
        self.store.append(capture(), PublishStatus.ACKNOWLEDGED, 0)
        self.store.list_metadata()
        with closing(sqlite3.connect(self.path, autocommit=True)) as connection:
            connection.execute("UPDATE entries SET target_name='Changed synthetic target'")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(HistoryError, "invalid_history_store"):
            self.store.list_metadata()
        self.assertEqual(self.path.read_bytes(), before)
