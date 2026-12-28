"""Production v2 Library attribution and related History/Schedule transaction tests."""

import json
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from test_history_repository import capture
from test_scheduling import NOW, definition, request

from custom_components.vestahome import attribution_retention, content_backup
from custom_components.vestahome.attribution_requests import schedule as attribute_schedule
from custom_components.vestahome.attribution_store import AttributionStore, attributed
from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.history import HistoryError
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.history_repository import HistoryRepository
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.attribution_fixture import leave_one_attribution_slot
from tests.test_connected_library import Fence


class LibraryAttributionCases:
    product = "Flagship"

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="vestahome-attribution-")))
        owner = InstallationRepository(self.root / "content" / "library.sqlite3")
        self.scope = owner.validate_startup().collection_id
        self.library = owner.repository
        self.audit = AttributionStore(
            self.library.database._path.with_name("action-attribution.sqlite3")
        )
        roles = ConnectedRoleStore(self.library.database._path.with_name("roles.sqlite3"))
        self.actor = ServerActor("creator", "fixture-user", "fixture-token")
        group = str(uuid4())

        def register(value):
            value["groups"][group] = "User"
            value["computers"][self.actor.client] = dict(
                user=self.actor.user, token=self.actor.token, group=group, approved=True
            )

        roles.change(roles.read()["revision"], register, lambda: None)
        self.authority = ConnectedAuthority(roles)

    def send(self, op, *, attribution=True, **fields):
        payload = dict(version=2, op=op, **fields)
        if self.product == "Note" and op != "policy":
            payload["product"] = "Note"
        return json.loads(
            dispatch(
                self.library,
                self.authority,
                self.actor,
                json.dumps(payload),
                Fence(),
                self.audit if attribution else None,
            )
        )["result"]

    def generation(self):
        return self.send("policy")["generation"]

    def prepare(self, command, **arguments):
        fields = dict(
            command=command,
            arguments=arguments,
            collection=self.scope,
            generation=self.generation(),
        )
        reserved = self.send("prepare", **fields)
        return fields | {"token": reserved["token"], "confirmed": reserved["confirmation_required"]}

    def create(self, name="Synthetic board"):
        frame = NoteMessage.blank() if self.product == "Note" else LogicalMessage.blank()
        return self.prepare(
            "create", name=name, category_id=SAVED_CATEGORY_ID, message=frame.to_data()
        )

    def original(self, prepared):
        return self.send("reconcile", token=prepared["token"])

    def test_library_fault_rolls_back_actor_and_content_and_retry_preserves_first_actor(self):
        prepared = self.create()
        nonce = prepared["token"]["nonce"]
        self.assertFalse(self.audit.path.exists())
        with (
            patch.object(self.library, "_before_commit", side_effect=OSError("synthetic")),
            self.assertRaises(LibraryStorageError),
        ):
            self.send("execute", **prepared)
        self.assertIsNone(self.original(prepared))
        self.assertIsNone(self.audit.resolve(self.scope, "create", nonce))
        with (
            patch.object(self.library, "_after_commit", side_effect=OSError("lost reply")),
            self.assertRaises(LibraryStorageError),
        ):
            self.send("execute", **prepared)
        receipt = self.original(prepared)
        identity, revision = receipt["references"][0]
        restarted = AttributionStore(self.audit.path)
        self.assertEqual(restarted.resolve(self.scope, "create", nonce), "creator")
        self.assertEqual(
            restarted.resolve(self.scope, "create", f"record:{identity}:{revision}"), "creator"
        )
        before = self.audit.path.read_bytes()
        self.assertEqual(self.send("execute", **prepared), receipt)
        self.assertEqual(self.audit.path.read_bytes(), before)
        self.assertEqual(self.send("get", identity=identity)["revision"], revision)

    def test_capacity_refusal_preserves_original_and_reopens_after_verified_retention(self):
        prior = self.create()
        receipt = self.send("execute", **prior)
        identity, revision = receipt["references"][0]
        prepared = self.create("Requires two stamps")
        self.audit.record("retired", (("create", "older", "creator"),))
        leave_one_attribution_slot(self.audit, scope=self.scope)
        generation = self.generation()
        # Inserting the operation stamp fits. The display stamp must roll both back.
        with self.assertRaisesRegex(LibraryStorageError, "attribution_capacity"):
            self.send("execute", **prepared)
        self.assertIsNone(self.original(prepared))
        self.assertIsNone(self.audit.resolve(self.scope, "create", prepared["token"]["nonce"]))
        self.audit.record("retired", (("create", "newer", "creator"),))
        data, archive = self.audit.path.parent, self.root / "archive"
        reopened = InstallationRepository(data / "library.sqlite3")
        self.assertEqual(reopened.validate_startup().collection_id, self.scope)
        self.library = reopened.repository
        self.audit = AttributionStore(self.audit.path)
        self.assertEqual(self.generation(), generation)
        self.assertEqual(self.original(prior), receipt)
        self.assertEqual(self.send("get", identity=identity)["revision"], revision)
        self.assertIsNone(self.original(prepared))
        before = self.audit.snapshot()
        self.assertEqual(len(before), 20_000)
        content_backup.backup(data, archive)
        plan = attribution_retention.plan_retention(data)
        self.assertEqual((plan.scopes, plan.removable), (("retired",), 2))
        with (
            patch.object(attribution_retention, "_before_commit", side_effect=OSError()),
            self.assertRaises(content_backup.BackupError),
        ):
            attribution_retention.apply_retention(data, archive, plan, confirm=True)
        self.assertEqual(self.audit.snapshot(), before)
        self.assertEqual(
            attribution_retention.apply_retention(data, archive, plan, confirm=True), 2
        )
        self.assertEqual(content_backup.validate_backup(archive).attribution, before)
        self.assertEqual(self.original(prior), receipt)
        self.assertEqual(
            self.audit.resolve(self.scope, "create", f"record:{identity}:{revision}"), "creator"
        )
        fresh = self.create("Reviewed after maintenance")
        self.assertEqual(self.send("execute", **fresh), self.original(fresh))
        self.assertIsNone(self.original(prepared))

    def test_corrupt_version_and_missing_sidecar_refuse_content_commit(self):
        prepared = self.create()
        self.audit.initialize()
        with closing(sqlite3.connect(self.audit.path)) as connection:
            connection.execute("PRAGMA user_version=99")
        with self.assertRaises(LibraryStorageError):
            self.send("execute", **prepared)
        self.assertIsNone(self.original(prepared))
        self.audit.path.unlink()
        with self.assertRaises(LibraryStorageError):
            self.send("execute", **prepared)
        self.assertFalse(self.audit.path.exists())

    def test_original_replay_does_not_create_attribution_for_an_unattributed_commit(self):
        prepared = self.create()
        receipt = self.send("execute", attribution=False, **prepared)
        self.audit.initialize()
        prior = self.audit.path.read_bytes()
        self.assertEqual(self.send("execute", **prepared), receipt)
        self.assertEqual(self.audit.path.read_bytes(), prior)
        self.assertIsNone(self.audit.resolve(self.scope, "create", prepared["token"]["nonce"]))

    def test_wal_is_rejected_without_changing_mode_or_committing_content(self):
        prepared = self.create()
        with closing(sqlite3.connect(self.library.database._path, autocommit=True)) as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
        with self.assertRaises(LibraryStorageError):
            self.send("execute", **prepared)
        self.assertIsNone(self.original(prepared))
        with closing(sqlite3.connect(self.library.database._path, autocommit=True)) as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone(), ("wal",))

    def test_bulk_purge_retires_only_eligible_stamps_and_preserves_originals(self):
        create = []
        created = []
        for name in ("First board", "Second board"):
            prepared = self.create(name)
            create.append(prepared)
            created.append(self.send("execute", **prepared))
        references = [receipt["references"][0] for receipt in created]
        identities, revisions = map(list, zip(*references, strict=True))
        delete = self.prepare(
            "delete_selected",
            identities=identities,
            revisions=revisions,
            generation=self.generation(),
        )
        self.assertEqual(self.send("execute", **delete)["affected"], 2)
        purged_revisions = [
            self.send("get", identity=identity)["revision"] for identity in identities
        ]
        purge = self.prepare(
            "purge_selected",
            identities=identities,
            revisions=purged_revisions,
            generation=self.generation(),
        )
        prefix = f"record:{identities[0]}:"
        retained = (
            ("create", prefix + "0", "creator"),
            ("create", prefix + "01", "creator"),
            ("create", prefix + "1\0suffix", "creator"),
            ("create", prefix + "999", "creator"),
            ("create", prefix + "9223372036854775808", "creator"),
            ("create", f"record:{uuid4()}:1", "creator"),
            ("schedule_creator", prefix + "1", "creator"),
        )
        self.audit.record(self.scope, retained)
        before = self.audit.snapshot()
        with (
            patch.object(self.library, "_before_commit", side_effect=OSError("synthetic")),
            self.assertRaises(LibraryStorageError),
        ):
            self.send("execute", **purge)
        self.assertEqual(self.audit.snapshot(), before)
        self.assertIsNone(self.original(purge))

        statements = []
        connect = self.library.database._connect

        def trace(*, readonly):
            connection = connect(readonly=readonly)
            connection.set_trace_callback(statements.append)
            return connection

        with patch.object(self.library.database, "_connect", side_effect=trace):
            purged = self.send("execute", **purge)
        retired = [
            sql
            for sql in statements
            if sql.startswith("DELETE FROM actor_metadata.actions WHERE scope=")
        ]
        self.assertEqual(len(retired), 2)
        self.assertEqual(purged["affected"], 2)
        self.assertEqual(self.original(purge), purged)
        for prepared, receipt, (identity, revision) in zip(
            create, created, references, strict=True
        ):
            self.assertIsNone(
                self.audit.resolve(self.scope, "create", f"record:{identity}:{revision}")
            )
            self.assertEqual(
                self.audit.resolve(self.scope, "create", prepared["token"]["nonce"]), "creator"
            )
            self.assertEqual(self.original(prepared), receipt)
        for action, subject, actor in retained:
            self.assertEqual(self.audit.resolve(self.scope, action, subject), actor)
        with self.assertRaisesRegex(LibraryError, "item_gone"):
            self.send("get", identity=identities[0])


class FlagshipAttributionTests(LibraryAttributionCases, unittest.TestCase):
    pass


class NoteAttributionTests(LibraryAttributionCases, unittest.TestCase):
    product = "Note"


class HistoryAndScheduleAttributionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(
            self.enterContext(TemporaryDirectory(prefix="vestahome-history-attribution-"))
        )

    def test_history_delete_rollover_and_fresh_id_reuse_retire_only_display_stamps(self):
        audit = AttributionStore(self.root / "attribution.sqlite3")
        history = HistoryRepository(self.root / "publication.sqlite3", attribution=audit)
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
        store = ScheduleStore(self.root / "publication.sqlite3")
        state = store.initialize()
        audit = AttributionStore(self.root / "attribution.sqlite3")
        payload = request(state, id=str(uuid4()), definition=definition())
        call = partial(store.mutate, payload, NOW, "UTC")
        with patch.object(store, "_before_commit", side_effect=OSError("synthetic")):
            with self.assertRaises(ScheduleError):
                attribute_schedule(call, audit, "creator", payload)
        self.assertEqual(store.snapshot()["entries"], [])
        self.assertIsNone(audit.resolve(state["store_id"], "schedule_creator", payload["id"]))
        attribute_schedule(call, audit, "creator", payload)
        reopened = ScheduleStore(store.path).snapshot()
        self.assertEqual(len(reopened["entries"]), 1)
        self.assertEqual(
            AttributionStore(audit.path).resolve(
                state["store_id"], "schedule_creator", payload["id"]
            ),
            "creator",
        )
