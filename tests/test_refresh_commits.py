"""Real isolated History/Schedule/settings commits signal; reads and rollback do not."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests import role_fixture
from tests.test_history_repository import capture
from tests.test_scheduling import NOW, definition, request
from tests.test_shared_settings import BOARDS, CONTEXT, ZONES, Permit, initial, next_state


class RefreshCommitOwnerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory, self.signals = Path(directory.name), []

    def test_computer_reapproval_signal_observes_committed_role_snapshot(self):
        store = ConnectedRoleStore(self.directory / "computers")
        role_fixture.enroll(store, 0, "client-a", "user-a", "token-a", before_commit=lambda: None)

        def observe(scopes):
            self.signals.append((scopes, store.snapshot))

        store._refresh_notify = observe
        store.change(
            1,
            lambda value: value["computers"]["client-a"].update(approved=True),
            lambda: None,
        )
        ((scopes, snapshot),) = self.signals
        self.assertIn("computers", scopes)
        self.assertEqual(snapshot["revision"], 2)
        self.assertTrue(snapshot["computers"]["client-a"]["approved"])

    def test_history_signal_follows_real_commit_even_when_result_is_lost(self):
        store = HistoryRepository(self.directory / "publication.sqlite3")
        store._refresh_notify = self.signals.append
        store.create()
        self.assertEqual(self.signals, [("history",)])
        self.signals.clear()
        store.list_metadata()
        self.assertEqual(self.signals, [])
        with patch.object(store, "_before_commit", side_effect=OSError("synthetic-private")):
            with self.assertRaises(HistoryError):
                store.append(capture(), PublishStatus.ACKNOWLEDGED, 0)
        self.assertEqual(self.signals, [])
        record = capture()
        with patch.object(store, "_after_commit", side_effect=OSError("synthetic-private")):
            with self.assertRaises(HistoryError):
                store.append(record, PublishStatus.ACKNOWLEDGED, 0)
        self.assertEqual(self.signals, [("history",)])
        self.assertEqual(store.get(record.summary.identity, 1), record)

    def test_schedule_initialization_and_mutation_signal_without_read_loop(self):
        store = ScheduleStore(self.directory / "publication.sqlite3")
        store._refresh_notify = self.signals.append
        state = store.initialize()
        self.assertEqual(self.signals, [("schedules",)])
        self.signals.clear()
        store.snapshot()
        self.assertEqual(self.signals, [])
        payload = request(state, id=str(uuid4()), definition=definition())
        store.mutate(payload, NOW, "UTC")
        self.assertEqual(self.signals, [("schedules",)])
        self.signals.clear()
        store.snapshot()
        self.assertEqual(self.signals, [])

    def test_shared_settings_original_lookup_and_replay_do_not_signal_again(self):
        store = SharedSettingsStore(self.directory / "shared-settings", CONTEXT)
        store._refresh_notify = self.signals.append
        before = initial()
        store.initialize(before, BOARDS, ZONES)
        self.assertEqual(self.signals, [("boards", "schedules")])
        self.signals.clear()
        after, operation = next_state(before), str(uuid4())
        store.read()
        self.assertIsNone(store.lookup(operation, "admin-a"))
        self.assertEqual(self.signals, [])
        store.update(operation, "admin-a", before, after, BOARDS, ZONES, Permit())
        self.assertEqual(self.signals, [("boards", "schedules")])
        self.signals.clear()
        self.assertEqual(store.lookup(operation, "admin-a"), after)
        store.update(operation, "admin-a", before, after, BOARDS, ZONES, Permit())
        self.assertEqual(self.signals, [])
