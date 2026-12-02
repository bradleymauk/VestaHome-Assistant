"""Real temporary SQLite commits and failures; no HA, sockets or physical sends."""

import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from dataclasses import replace
from functools import partial
from unittest.mock import patch
from uuid import uuid4

from test_catalog_storage import CatalogStorageFixture
from test_history_repository import capture
from test_scheduling import NOW, definition, request

from custom_components.vestahome.attribution_requests import request as attributed_request
from custom_components.vestahome.attribution_store import AttributionStore, attributed
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.history_publication import publish_playground
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.user_profiles import UserProfiles
from tests.test_user_profiles import seed_profile

_CRASH = """
import json,os,sys
from pathlib import Path
from custom_components.vestahome.attribution_store import AttributionStore,attributed
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_receipts import OperationToken
from tools.validate import deny_network
sys.addaudithook(deny_network)
path,audit,mode,catalog,raw=sys.argv[1:]
library=CatalogRepository(path,Path('custom_components/vestahome/graphic-catalog-v1.json').read_text(encoding='utf-8')) if catalog=='True' else SqliteLibrary(path)
library.validate_startup()
token=OperationToken(*json.loads(raw))
setattr(library,'_'+mode+'_commit',lambda *args:os._exit(73))
with attributed(AttributionStore(audit),'creator','create',token.nonce):
    library.execute(token,'create',name='Crash board',category_id=SAVED_CATEGORY_ID,message=LogicalMessage.blank())
"""


class AttributionCases(CatalogStorageFixture):
    def test_process_exit_before_and_after_commit_preserves_matching_actor_and_receipt(self):
        library = self.library()
        audit = AttributionStore(self.root / "crash-attribution.sqlite3")
        audit.initialize()
        scope = library.validate_startup().collection_id
        for mode in ("before", "after"):
            with self.subTest(mode=mode):
                token = library.prepare(
                    "create",
                    name="Crash board",
                    category_id=SAVED_CATEGORY_ID,
                    message=LogicalMessage.blank(),
                )
                child = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-W",
                        "error",
                        "-c",
                        _CRASH,
                        str(library.database._path),
                        str(audit.path),
                        mode,
                        str(self.catalog),
                        json.dumps([token.collection_id, token.sequence, token.nonce]),
                    ],
                    capture_output=True,
                    timeout=15,
                    check=False,
                )
                self.assertEqual(child.returncode, 73, child.stderr.decode())
                library.validate_startup()
                self.assertEqual(library.reconcile(token) is not None, mode == "after")
                self.assertEqual(
                    AttributionStore(audit.path).resolve(scope, "create", token.nonce),
                    "creator" if mode == "after" else None,
                )

    def library(self):
        if self.catalog:
            library = CatalogRepository(self.fresh(), self.text)
        else:
            library = SqliteLibrary(self.root / "library.sqlite3")
            library.database.create()
        library.validate_startup()
        return library

    def test_library_fault_rolls_back_actor_and_content_and_retry_preserves_first_actor(self):
        library = self.library()
        audit = AttributionStore(self.root / "attribution.sqlite3")
        arguments = {
            "name": "Synthetic",
            "category_id": SAVED_CATEGORY_ID,
            "message": LogicalMessage.blank(),
        }
        token = library.prepare("create", **arguments)
        self.assertFalse(audit.path.exists(), "A reservation must not create attribution.")
        scope = library.validate_startup().collection_id
        with attributed(audit, "original-user", "create", token.nonce):
            with patch.object(library, "_before_commit", side_effect=OSError("synthetic")):
                with self.assertRaises((OSError, LibraryStorageError)):
                    library.execute(token, "create", **arguments)
        self.assertIsNone(library.reconcile(token))
        self.assertIsNone(audit.resolve(scope, "create", token.nonce))
        with attributed(audit, "original-user", "create", token.nonce):
            with patch.object(library, "_after_commit", side_effect=OSError("lost reply")):
                with self.assertRaises(LibraryStorageError):
                    library.execute(token, "create", **arguments)
        receipt = library.reconcile(token)
        for identity, revision in receipt.references:
            self.assertEqual(
                audit.resolve(scope, "create", "record:" + identity + ":" + str(revision)),
                "original-user",
            )
        with attributed(audit, "different-user", "create", token.nonce):
            self.assertEqual(library.execute(token, "create", **arguments), receipt)
        restarted = AttributionStore(audit.path)
        self.assertEqual(restarted.resolve(scope, "create", token.nonce), "original-user")
        names = UserProfiles(self.root / "profiles.json")
        seed_profile(names, "original-user", "Alex")
        seed_profile(names, "original-user", "Sam")
        self.assertEqual(
            names.resolve_actor(restarted.resolve(scope, "create", token.nonce)),
            "VestaHome Assistant",
        )

    def test_budget_corrupt_version_and_missing_sidecar_refuse_content_commit(self):
        library = self.library()
        audit = AttributionStore(self.root / "attribution.sqlite3")
        arguments = dict(
            name="Synthetic board", category_id=SAVED_CATEGORY_ID, message=LogicalMessage.blank()
        )
        token = library.prepare("create", **arguments)
        with attributed(audit, "user", "create", token.nonce):
            with patch("custom_components.vestahome.attribution_store.LIMIT", 1):
                with self.assertRaises(LibraryStorageError):
                    library.execute(token, "create", **arguments)
            self.assertIsNone(library.reconcile(token))
            self.assertIsNone(
                audit.resolve(library.validate_startup().collection_id, "create", token.nonce)
            )
            with closing(sqlite3.connect(audit.path)) as connection:
                connection.execute("PRAGMA user_version=99")
            with self.assertRaises(LibraryStorageError):
                library.execute(token, "create", **arguments)
            self.assertIsNone(library.reconcile(token))
            audit.path.unlink()
            with self.assertRaises(LibraryStorageError):
                library.execute(token, "create", **arguments)
            self.assertFalse(audit.path.exists())

    def test_legacy_receipt_replay_does_not_invent_a_new_author(self):
        library = self.library()
        arguments = dict(
            name="Legacy board", category_id=SAVED_CATEGORY_ID, message=LogicalMessage.blank()
        )
        token = library.prepare("create", **arguments)
        result = library.execute(token, "create", **arguments)
        audit = AttributionStore(self.root / "attribution.sqlite3")
        with attributed(audit, "current-user", "create", token.nonce):
            self.assertEqual(library.execute(token, "create", **arguments), result)
        self.assertIsNone(
            audit.resolve(library.validate_startup().collection_id, "create", token.nonce)
        )

    def test_wal_is_rejected_without_changing_mode_or_committing_content(self):
        library = self.library()
        token = library.prepare("add_category", "Unsafe journal")
        audit = AttributionStore(self.root / "attribution.sqlite3")
        with closing(sqlite3.connect(library.database._path, autocommit=True)) as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
        with (
            attributed(audit, "creator", "add_category", token.nonce),
            self.assertRaises(LibraryStorageError),
        ):
            library.execute(token, "add_category", "Unsafe journal")
        self.assertIsNone(library.reconcile(token))
        with closing(sqlite3.connect(library.database._path, autocommit=True)) as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("wal",))

    def test_virtual_publication_actor_current_and_history_share_one_commit(self):
        library = self.library()
        history = HistoryRepository(self.root / "history.sqlite3")
        state = history.create()
        audit = AttributionStore(self.root / "attribution.sqlite3")
        record = replace(capture(source="playground"), actor_id="creator")
        with attributed(audit, record.actor_id, "publish", record.summary.identity):
            with patch.object(history, "_before_commit", side_effect=OSError("synthetic")):
                with self.assertRaises(HistoryError):
                    publish_playground(history, library, record, 0, 0)
        self.assertEqual(library.get_playground().revision, 0)
        self.assertEqual(history.list_metadata()[0].revision, 0)
        self.assertIsNone(audit.resolve(state.store_id, "publish", record.summary.identity))
        with attributed(audit, record.actor_id, "publish", record.summary.identity):
            publish_playground(history, library, record, 0, 0)
            publish_playground(history, library, record, 0, 0)
        self.assertEqual(
            audit.resolve(state.store_id, "publish", record.summary.identity), "creator"
        )
        self.assertEqual(library.get_playground().revision, 1)

    def test_permanent_board_purge_retires_display_stamps_with_content_and_receipts(self):
        library = self.library()
        audit = AttributionStore(self.root / "attribution.sqlite3")
        scope = library.validate_startup().collection_id

        def execute(action, actor, **arguments):
            token = library.prepare(action, **arguments)
            with attributed(audit, actor, action, token.nonce):
                return token, library.execute(token, action, **arguments)

        create, created = execute(
            "create",
            "creator",
            name="Purge fixture",
            category_id=SAVED_CATEGORY_ID,
            message=LogicalMessage.blank(),
        )
        identity, revision = created.references[0]
        stamp = f"record:{identity}:{revision}"
        _, deleted = execute("delete", "deleter", identity=identity, revision=revision)
        _, trashed_revision = deleted.references[0]
        _, restored = execute("restore", "restorer", identity=identity, revision=trashed_revision)
        self.assertEqual(audit.resolve(scope, "create", stamp), "creator")
        _, deleted = execute(
            "delete", "deleter", identity=identity, revision=restored.references[0][1]
        )
        arguments = dict(identity=identity, revision=deleted.references[0][1])
        token = library.prepare("purge", **arguments)
        with attributed(audit, "deleter", "purge", token.nonce):
            with (
                patch.object(library, "_before_commit", side_effect=OSError("synthetic")),
                self.assertRaises(LibraryStorageError),
            ):
                library.execute(token, "purge", **arguments)
            self.assertEqual(audit.resolve(scope, "create", stamp), "creator")
            self.assertIsNone(library.reconcile(token))
            purged = library.execute(token, "purge", **arguments)
        self.assertIsNone(audit.resolve(scope, "create", stamp))
        self.assertIsNone(audit.resolve(scope, "purge", token.nonce))
        self.assertEqual(audit.resolve(scope, "create", create.nonce), "creator")
        self.assertEqual(library.reconcile(create), created)
        self.assertEqual(library.reconcile(token), purged)

    def test_history_delete_rollover_and_fresh_id_reuse_retire_only_display_stamps(self):
        audit = AttributionStore(self.root / "attribution.sqlite3")
        history = HistoryRepository(self.root / "history.sqlite3", attribution=audit)
        scope = history.create().store_id
        first = capture()
        key = first.summary.identity
        saved_utc = "2026-10-18T10:00:00Z"
        saver = key + ":" + saved_utc
        with attributed(audit, "original", "publish", key, saver=("saver", saved_utc)):
            history.append(first, PublishStatus.ACKNOWLEDGED, 0)
        operation = str(uuid4())
        with (
            patch.object(history, "_before_commit", side_effect=OSError("synthetic")),
            self.assertRaises(HistoryError),
        ):
            history.delete(scope, 1, operation, (key,))
        self.assertEqual(audit.resolve(scope, "publish", key), "original")
        self.assertEqual(audit.resolve(scope, "history_saver", saver), "saver")
        deleted = history.delete(scope, 1, operation, (key,))
        self.assertEqual(history.delete(scope, 1, operation, (key,)), deleted)
        self.assertIsNone(audit.resolve(scope, "history_saver", saver))
        self.assertIsNone(audit.resolve(scope, "publish", key))
        with self.assertRaises(HistoryError):
            history.append(first, PublishStatus.ACKNOWLEDGED, 0)
        # A pre-upgrade orphan must not be inherited on a fresh capture.
        audit.record(scope, (("publish", key, "legacy"), ("history_saver", saver, "legacy")))
        with attributed(audit, "fresh", "publish", key):
            history.append(first, PublishStatus.ACKNOWLEDGED, 2)
        current, *original = history.delete(scope, 1, operation, (key,))
        self.assertEqual(original, list(deleted[1:]))
        self.assertEqual(current.revision, 3)
        self.assertEqual(audit.resolve(scope, "publish", key), "fresh")
        self.assertIsNone(audit.resolve(scope, "history_saver", saver))
        # Keep the first capture strictly older under both supported sort orders.
        for revision in range(3, 33):
            record = capture(revision)
            record = replace(
                record, summary=replace(record.summary, published_utc="2026-10-18T11:00:00Z")
            )
            history.append(record, PublishStatus.ACKNOWLEDGED, revision)
        self.assertIsNone(audit.resolve(scope, "publish", key))
        self.assertEqual(len(history.list_metadata()[1]), 30)

    def test_schedule_definition_and_creator_rollback_together_and_survive_restart(self):
        store = ScheduleStore(self.root / "schedules.sqlite3")
        state = store.initialize()
        audit = AttributionStore(self.root / "attribution.sqlite3")
        payload = request(state, id=str(uuid4()), definition=definition())
        call = partial(store.mutate, payload, NOW, "UTC")
        with patch.object(store, "_before_commit", side_effect=OSError("synthetic")):
            with self.assertRaises(ScheduleError):
                attributed_request(call, audit, "creator", json.dumps(payload), schedule=True)
        self.assertEqual(store.snapshot()["entries"], [])
        self.assertIsNone(audit.resolve(state["store_id"], "schedule_creator", payload["id"]))
        attributed_request(call, audit, "creator", json.dumps(payload), schedule=True)
        reopened = ScheduleStore(store.path).snapshot()
        self.assertEqual(len(reopened["entries"]), 1)
        self.assertEqual(
            AttributionStore(audit.path).resolve(
                state["store_id"], "schedule_creator", payload["id"]
            ),
            "creator",
        )


class UserAttributionTests(AttributionCases, unittest.TestCase):
    catalog = False


class CatalogAttributionTests(AttributionCases, unittest.TestCase):
    catalog = True
