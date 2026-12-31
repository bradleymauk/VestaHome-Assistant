"""Shared merge vectors; no HA runtime, device, credential or production data."""

import hashlib
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from custom_components.vestahome.attribution_retention import _history_retention
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_names import comparison_key
from custom_components.vestahome.domain.message import NoteMessage
from custom_components.vestahome.domain.owned_merge_names import allocate
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.history_repository import TYPED_HISTORY_VERSION, HistoryRepository
from custom_components.vestahome.history_wire import dispatch as history_dispatch
from custom_components.vestahome.owned_merge import board
from custom_components.vestahome.owned_merge_history import execute
from tests.test_connected_library import ConnectedLibraryFixture, Fence

ROOT = Path(__file__).resolve().parents[1]


def note_content():
    frame = NoteMessage.blank().to_data()
    frame["bits"][0][0] = "Heart"
    return encode(NoteMessage.from_data(frame))


def bound_operation(client="alice"):
    value = bytearray(uuid4().bytes)
    digest = hashlib.sha256(("vestahome:merge-operation:v1:" + client).encode()).digest()
    value[:8] = digest[:8]
    value[6] = 0x80 | (digest[6] & 0x0F)
    value[9] = (digest[6] & 0xF0) | (value[9] & 0x0F)
    return str(UUID(bytes=bytes(value)))


class SharedNameTests(unittest.TestCase):
    def test_independent_shared_name_vectors(self):
        path = ROOT / "contracts/spec/test-vectors/owned-merge-names-v1.json"
        cases = json.loads(path.read_text(encoding="utf-8"))["cases"]

        def expand(parts):
            return "".join(text * count for text, count in parts)

        for case in cases:
            with self.subTest(case=case["id"]):
                occupied = {comparison_key(expand(value)) for value in case["occupied"]}
                author = None if case["author"] is None else expand(case["author"])
                actual = allocate(
                    expand(case["name"]), author, occupied.__contains__, len(occupied)
                )
                self.assertEqual(expand(case["expected"]), actual)


class OwnedMergeTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_origin_batch_preserves_order_and_source_authorization(self):
        payload = self.payload()
        receipt = self.call(payload)
        missing = str(uuid4())
        request = {
            "version": 2,
            "op": "merge_origins",
            "collection": payload["collection"],
            "source": payload["source"],
            "entries": [
                {"kind": "category", "identity": missing, "format": 1},
                {"kind": "board", "identity": payload["identity"], "format": 2},
            ],
        }
        rows = self.call(request)["entries"]
        self.assertIsNone(rows[0]["association"])
        self.assertEqual(receipt["canonical"], rows[1]["association"]["canonical"])
        self.assertEqual(payload["identity"], rows[1]["identity"])
        duplicate = request | {"entries": [request["entries"][0]] * 2}
        with self.assertRaises(LibraryError):
            self.call(duplicate)
        with self.assertRaises(LibraryError):
            self.call(request, "bob")

    def payload(
        self,
        *,
        kind="board",
        source=None,
        identity=None,
        operation=None,
        name="Incoming",
        deleted=False,
    ):
        return dict(
            version=2,
            op="merge_apply",
            collection=self.request("alice", "policy")["collection"],
            source=source or str(uuid4()),
            kind=kind,
            identity=identity or str(uuid4()),
            operation=operation or str(uuid4()),
            entry=dict(
                name=name,
                category="Saved",
                category_origin=None,
                captured_utc="2026-10-01T12:00:00.0000000Z",
                deleted=deleted,
                deleted_utc=None,
                creator="self",
                message=self.message,
            ),
        )

    def call(self, payload, actor="alice"):
        captured = dispatch(
            self.repository, self.authority, self.actors[actor], json.dumps(payload), Fence()
        )
        return board(self.repository, captured.access, captured.request, Fence().claim)

    def test_resolution_returns_commit_or_persists_refusal_before_late_apply(self):
        for already_committed in (False, True):
            with self.subTest(already_committed=already_committed):
                value = self.payload(operation=bound_operation())
                resolution = {key: field for key, field in value.items() if key != "entry"}
                resolution["op"] = "merge_resolve"
                committed = self.call(value) if already_committed else None
                result = self.call(resolution)
                self.assertEqual(result, self.call(resolution | {"op": "merge_original"}))
                self.assertEqual(result, self.call(resolution))
                if committed is not None:
                    self.assertEqual(committed, result)
                else:
                    self.assertEqual("merge_operation_closed", result["reason"])
                    with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                        self.call(value)
                self.repository.validate_startup()

    def test_collision_origin_reconnect_and_purge_do_not_duplicate(self):
        first = self.payload()
        initial = self.call(first)
        second = self.payload()
        renamed = self.call(second)
        self.assertEqual("Incoming", initial["name"])
        self.assertEqual("Incoming - Unknown author", renamed["name"])
        self.assertEqual(renamed, self.call(second))
        repeated = second | {"operation": str(uuid4())}
        self.assertEqual(renamed["canonical"], self.call(repeated)["canonical"])
        record = self.request("alice", "get", identity=renamed["canonical"])
        self.assertFalse(record["ownership"]["private"])
        self.assertEqual(second["entry"]["captured_utc"], record["captured_utc"])
        original = self.call(
            {
                key: second[key]
                for key in ("version", "collection", "source", "operation", "kind", "identity")
            }
            | {"op": "merge_original"}
        )
        self.assertEqual(renamed, original)
        self.repository.validate_startup()

    def test_note_board_keeps_product_scoped_name_tags_and_deletion_after_reopen(self):
        self.call(self.payload())
        for deleted in (False, True):
            value = self.payload(deleted=deleted)
            value["op"] = "merge_metadata_apply"
            value["entry"].update(message=note_content(), tags=["Merge"])
            if deleted:
                value["entry"]["deleted_utc"] = "2026-10-02T12:00:00.0000000Z"
            result = self.call(value)
            self.assertEqual("Incoming", result["name"])
            self.repository.validate_startup()
            original = {key: part for key, part in value.items() if key != "entry"}
            original["op"] = "merge_metadata_original"
            self.assertEqual(result, self.call(original))
            with self.assertRaises(LibraryError):
                self.call(original, "bob")
            with self.repository.board_scope("Note"):
                item = self.repository._transaction(
                    lambda catalog, key=result["canonical"]: catalog.records.item(key),
                    access=self.authority.capture(self.actors["alice"]),
                )
            self.assertEqual("Note", item.device_type)
            self.assertEqual(note_content()["frame"], item.message.to_data())
            self.assertEqual(["Merge"], [tag.display for tag in item.tags.tags])
            self.assertEqual(deleted, item.trashed)
            self.assertEqual(value["entry"]["deleted_utc"], item.deleted_utc)
            self.assertEqual(
                result["canonical"], self.call(value | {"operation": str(uuid4())})["canonical"]
            )
        duplicate = self.payload()
        duplicate["entry"]["message"] = note_content()
        self.assertEqual("Incoming - Unknown author", self.call(duplicate)["name"])

    def test_malformed_or_untyped_note_frames_cannot_bind_an_origin(self):
        value = self.payload()
        wrong_bit = note_content()
        wrong_bit["frame"]["bits"][0][0] = "Degree"
        for message in (
            wrong_bit,
            note_content()["frame"],
            note_content() | {"product": "Flagship"},
            note_content() | {"frame": self.message},
            note_content() | {"extra": None},
            note_content() | {"kind": "rotation"},
        ):
            value["entry"]["message"] = message
            with self.assertRaises(LibraryError):
                self.call(value)
        self.assertIsNone(
            self.call({k: v for k, v in value.items() if k != "entry"} | {"op": "merge_original"})
        )

    def test_unrelated_group_cannot_claim_a_source_or_original(self):
        value = self.payload()
        self.call(value)
        with self.assertRaises(LibraryError):
            self.call(value | {"operation": str(uuid4())}, "bob")
        with self.assertRaises(LibraryError):
            self.call(
                {
                    key: value[key]
                    for key in ("version", "collection", "source", "operation", "kind", "identity")
                }
                | {"op": "merge_original"},
                "bob",
            )

    def test_deleted_import_preserves_actual_deletion_time(self):
        value = self.payload(deleted=True)
        value["entry"]["deleted_utc"] = "2026-10-02T12:00:00.0000000Z"
        result = self.call(value)
        item = self.repository._transaction(
            lambda catalog: catalog.records.item(result["canonical"]),
            access=self.authority.capture(self.actors["alice"]),
        )
        self.assertTrue(item.trashed)
        self.assertEqual(value["entry"]["deleted_utc"], item.deleted_utc)
        self.assertEqual("Saved", item.deleted_category_name)
        self.repository.validate_startup()

    def test_deleted_board_keeps_retired_category_snapshot_without_reactivating_it(self):
        value = self.payload(deleted=True)
        value["entry"].update(
            category="Retired category", deleted_utc="2026-10-02T12:00:00.0000000Z"
        )
        result = self.call(value)
        item = self.repository._transaction(
            lambda catalog: catalog.records.item(result["canonical"]),
            access=self.authority.capture(self.actors["alice"]),
        )
        self.assertEqual("Retired category", item.deleted_category_name)
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID

        self.assertEqual(SAVED_CATEGORY_ID, item.category_id)
        self.repository.validate_startup()

    def test_changed_request_cannot_reuse_original_operation(self):
        value = self.payload()
        self.call(value)
        with self.assertRaises(LibraryError):
            self.call(value | {"entry": value["entry"] | {"name": "Different"}})

    def test_duplicate_name_in_another_group_is_independent(self):
        self.call(self.payload())
        other = self.call(self.payload(), "bob")
        self.assertEqual("Incoming", other["name"])

    def test_category_origin_reuses_registry_and_holds_unpermitted_creation(self):
        value = self.payload(kind="category") | {"entry": {"name": "Fresh category"}}
        held = self.call(value)
        self.assertEqual("merge_category_unavailable", held["reason"])
        self.assertIsNone(held["canonical"])
        created = self.call(
            self.payload(kind="category") | {"entry": {"name": "Fresh category"}}, "admin"
        )
        reused = self.call(self.payload(kind="category") | {"entry": {"name": "Fresh category"}})
        self.assertEqual(created["canonical"], reused["canonical"])
        self.repository.validate_startup()

    def test_catalog_import_keeps_identity_time_and_later_shared_edits(self):
        value = self.payload(kind="catalog", identity="b34fa6e0-4d76-4fcb-9f82-51dad74b0002")
        value["entry"] = dict(
            name="Candle",
            category="Birthday",
            deleted=True,
            purged=False,
            deleted_utc="2026-10-02T12:00:00.0000000Z",
        )
        self.assertEqual("merge_catalog_permission", self.call(value)["reason"])
        value = value | {"source": str(uuid4()), "operation": str(uuid4())}
        result = self.call(value, "admin")
        self.assertEqual(value["identity"], result["canonical"])

        def inspect(catalog):
            self.assertTrue(catalog.get(value["identity"]).hidden)
            self.assertEqual(
                value["entry"]["deleted_utc"],
                catalog.connection.execute(
                    "SELECT deleted_utc FROM catalog_deletions WHERE id=?", (value["identity"],)
                ).fetchone()[0],
            )

        self.repository._transaction(inspect, access=self.authority.capture(self.actors["admin"]))
        later = value | {
            "source": str(uuid4()),
            "operation": str(uuid4()),
            "entry": value["entry"] | {"deleted": False, "deleted_utc": None},
        }
        self.assertEqual("merge_catalog_changed", self.call(later, "admin")["reason"])
        self.repository.validate_startup()

    def test_category_name_collision_trims_and_ignores_case_preserving_shared_spelling(self):
        first = self.call(
            self.payload(kind="category") | {"entry": {"name": "Existing category"}}, "admin"
        )
        second = self.call(
            self.payload(kind="category") | {"entry": {"name": "  EXISTING CATEGORY  "}}
        )
        self.assertEqual(first["canonical"], second["canonical"])
        category = self.repository._transaction(
            lambda catalog: catalog.records.category(first["canonical"]),
            access=self.authority.capture(self.actors["alice"]),
        )
        self.assertEqual("Existing category", category.name)

    def test_backup_keeps_imported_origins_and_receipts(self):
        from custom_components.vestahome.connected_library_repository import (
            ConnectedLibraryRepository,
        )

        value = self.payload()
        outcome = self.call(value)
        destination = self.directory / "merged-backup.sqlite3"
        self.repository.backup(destination)
        copied = ConnectedLibraryRepository(destination, self.text)
        copied.validate_startup()
        query = {
            key: value[key]
            for key in ("version", "collection", "source", "kind", "identity", "operation")
        } | {"op": "merge_original"}
        captured = dispatch(
            copied, self.authority, self.actors["alice"], json.dumps(query), Fence()
        )
        self.assertEqual(outcome, board(copied, captured.access, captured.request, Fence().claim))
        from custom_components.vestahome.connected_board_savers import read
        from custom_components.vestahome.publication_author import computer_actor

        saved = copied._transaction(
            lambda catalog: read(catalog.connection, outcome["canonical"]),
            access=captured.access,
        )
        self.assertEqual(saved, (computer_actor("alice"), value["entry"]["captured_utc"]))

    def test_failed_commit_cannot_leave_origin_or_receipt(self):
        from unittest.mock import patch

        value = self.payload()
        with patch.object(Fence, "claim", side_effect=LibraryError("synthetic_refusal")):
            with self.assertRaises(LibraryError):
                self.call(value)
        query = {
            key: value[key]
            for key in ("version", "collection", "source", "operation", "kind", "identity")
        } | {"op": "merge_original"}
        self.assertIsNone(self.call(query))
        self.assertEqual("committed", self.call(value)["state"])

    def test_concurrent_originals_for_one_origin_commit_one_record(self):
        from concurrent.futures import ThreadPoolExecutor

        value = self.payload()
        with ThreadPoolExecutor(max_workers=2) as workers:
            first = workers.submit(self.call, value)
            second = workers.submit(self.call, value | {"operation": str(uuid4())})
            self.assertEqual(first.result()["canonical"], second.result()["canonical"])
        self.repository.validate_startup()


class HistoricalMergeTests(ConnectedLibraryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.history = HistoryRepository(self.directory / "publication.sqlite3")
        self.history.create()
        self.host = SimpleNamespace(
            library=SimpleNamespace(service=SimpleNamespace(_history_owner=lambda: self.history))
        )

    def payload(
        self,
        *,
        identity=None,
        operation=None,
        captured="2026-10-01T12:00:00.0000000Z",
        creator="unknown",
    ):
        return dict(
            version=2,
            op="merge_apply",
            collection=self.request("alice", "policy")["collection"],
            source=getattr(self, "source", None) or str(uuid4()),
            kind="history",
            identity=identity or str(uuid4()),
            operation=operation or str(uuid4()),
            entry=dict(
                name="Old capture",
                category="Saved",
                category_origin=None,
                captured_utc=captured,
                deleted=False,
                deleted_utc=None,
                creator=creator,
                message=self.message,
            ),
        )

    def call(self, value, actor="alice"):
        captured = dispatch(
            self.repository, self.authority, self.actors[actor], json.dumps(value), Fence()
        )
        return execute(self.host, captured.access, captured.request, Fence().claim)

    def test_history_batch_preserves_retention_order_and_source_authorization(self):
        value = self.payload()
        receipt = self.call(value)
        request = {
            "version": 2,
            "op": "merge_origins",
            "collection": value["collection"],
            "source": value["source"],
            "entries": [
                dict(kind="history", identity=str(uuid4()), format=1),
                dict(kind="history", identity=value["identity"], format=1),
            ],
        }
        rows = self.call(request)["entries"]
        self.assertIsNone(rows[0]["association"])
        self.assertEqual(receipt["canonical"], rows[1]["association"]["canonical"])
        self.assertTrue(rows[1]["association"]["retained"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.call(request, "bob")
        mixed = request | {
            "entries": [request["entries"][0], request["entries"][1] | {"kind": "board"}]
        }
        with self.assertRaisesRegex(LibraryError, "invalid_operation"):
            self.call(mixed)

    def test_unknown_provenance_import_is_idempotent_and_not_a_publication(self):
        value = self.payload()
        result = self.call(value)
        self.assertEqual(result, self.call(value))
        state, rows, actors = self.history.read_projection()
        self.assertEqual(TYPED_HISTORY_VERSION, state.schema_version)
        self.assertEqual(1, len(rows))
        self.assertIsNone(rows[0].target_id)
        self.assertEqual("unknown", rows[0].source)
        self.assertEqual("Unknown board", rows[0].target_name)
        self.assertEqual(value["entry"]["captured_utc"], rows[0].published_utc)
        self.assertEqual({result["canonical"]: None}, actors)
        self.history.validate_startup()

    def test_history_import_keeps_captured_board_name_without_assigning_ha_target(self):
        value = self.payload()
        value["entry"]["name"] = "Published to Local Playground"
        result = self.call(value)
        self.assertEqual(result, self.call(value))
        _, rows = self.history.list_metadata()
        self.assertEqual("Local Playground", rows[0].target_name)
        self.assertIsNone(rows[0].target_id)
        self.assertEqual("unknown", rows[0].source)

    def test_previously_imported_history_recovers_name_in_list_and_exact_read(self):
        value = self.payload()
        value["entry"]["name"] = "Published to Local Playground Note"
        with patch(
            "custom_components.vestahome.owned_merge_history.captured_target_name",
            return_value="Unknown board",
        ):
            result = self.call(value)
        state, rows = self.history.list_metadata()
        self.assertEqual("Local Playground Note", rows[0].target_name)
        self.assertEqual(rows[0], self.history.get(result["canonical"], state.revision).summary)
        self.assertEqual(result, self.call(value))

    def test_note_history_failed_commit_leaves_no_capture_author_or_receipt(self):
        from unittest.mock import patch

        value = self.payload(creator="self")
        value["entry"]["message"] = note_content()
        before = self.history.list_metadata()
        with patch.object(Fence, "claim", side_effect=LibraryError("synthetic_refusal")):
            with self.assertRaises(LibraryError):
                self.call(value)
        self.history = HistoryRepository(self.directory / "publication.sqlite3")
        self.history.validate_startup()
        self.assertEqual(before, self.history.list_metadata())
        self.assertEqual({}, self.history.read_projection()[2])
        original = {key: part for key, part in value.items() if key != "entry"}
        self.assertIsNone(self.call(original | {"op": "merge_original"}))

    def test_imported_note_history_retains_exact_frame_and_author_without_publication(self):
        from custom_components.vestahome.publication_author import computer_actor

        def read(uid, state, **query):
            # An explicitly unknown origin suppresses an unrelated display stamp.
            stamps = SimpleNamespace(snapshot=lambda: [(state.store_id, "publish", uid, "peer")])

            def resolve(actor):
                return dict(
                    name="Alice" if actor == computer_actor("alice") else "Peer", accent=None
                )

            return json.loads(history_dispatch(self.history, json.dumps(query), stamps, resolve))

        for creator in ("unknown", "self"):
            value = self.payload(creator=creator)
            # The typed frame index must not depend on the sender's property order.
            value["entry"]["message"] = dict(reversed(note_content().items()))
            result = self.call(value)
            self.history = HistoryRepository(self.directory / "publication.sqlite3")
            self.history.validate_startup()
            original = {key: part for key, part in value.items() if key != "entry"}
            original["op"] = "merge_original"
            with patch.object(self.history, "_connect", wraps=self.history._connect) as opens:
                self.assertEqual(result, self.call(original))
                opens.assert_called_once_with(readonly=True)
            with self.assertRaises(LibraryError):
                self.call(original, "bob")
            state, rows = self.history.list_metadata()
            record = self.history.get(result["canonical"], state.revision)
            self.assertEqual("Note", record.summary.product)
            self.assertEqual("unknown", record.summary.source)
            self.assertIsNone(record.summary.target_id)
            self.assertEqual(value["entry"]["captured_utc"], record.summary.published_utc)
            self.assertEqual(note_content()["frame"], record.message.to_data())
            uid = result["canonical"]
            entry = next(row for row in read(uid, state, op="list")["entries"] if row["id"] == uid)
            point = read(
                uid,
                state,
                op="get",
                store_id=state.store_id,
                revision=str(state.revision),
                identity=uid,
            )
            self.assertEqual(entry["author"], "Alice" if creator == "self" else None)
            self.assertEqual(point["record"], entry | {"message": record.message.to_data()})
            self.assertEqual(1, sum(row.identity == result["canonical"] for row in rows))
        self.assertEqual(2, len(rows))
        self.assertEqual(
            (0, 0),
            self.history._run(
                lambda connection, _state: connection.execute(
                    "SELECT (SELECT count(*) FROM publication_activity), "
                    "(SELECT count(*) FROM virtual_board_current)"
                ).fetchone()
            ),
        )

    def test_resolution_before_first_import_fences_late_history_without_creating_entry(self):
        value = self.payload(operation=bound_operation())
        resolution = {key: field for key, field in value.items() if key != "entry"}
        resolution["op"] = "merge_resolve"
        result = self.call(resolution)
        self.assertFalse(result["retained"])
        self.assertEqual("merge_operation_closed", result["reason"])
        self.assertEqual(result, self.call(resolution | {"op": "merge_original"}))
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            self.call(value)
        self.assertFalse(self.history.list_metadata()[1])
        self.history.validate_startup()

    def test_outside_history_window_has_explicit_retention_outcome(self):
        for number in range(30):
            self.call(self.payload(captured=f"2026-10-01T12:00:{number:02}.0000000Z"))
        value = self.payload(captured="2000-01-01T09:00:00.0000000Z")
        result = self.call(value)
        self.assertFalse(result["retained"])
        query = {
            key: value[key]
            for key in ("version", "collection", "source", "kind", "identity", "operation")
        } | {"op": "merge_original"}
        self.assertEqual(result, self.call(query))
        state = self.history.validate_startup()
        expired = str(uuid4())
        eligible, operations = _history_retention(
            self.directory,
            state,
            (
                (state.store_id, "publish", result["canonical"], "alice"),
                (state.store_id, "publish", expired, "alice"),
            ),
            review_operations=True,
        )
        self.assertEqual(eligible, ((state.store_id, "publish", expired),))
        self.assertIn(result["canonical"], operations)
        self.assertIn(value["operation"], operations)

    def test_capture_retention_order_and_deletion_never_reimport(self):
        values = [
            self.payload(captured=f"2026-10-01T12:00:{number:02}.0000000Z") for number in range(31)
        ]
        for value in reversed(values):
            self.call(value)
        state, rows = self.history.list_metadata()
        self.assertEqual(30, len(rows))
        self.assertEqual(values[-1]["entry"]["captured_utc"], rows[0].published_utc)
        removed = rows[0].identity
        self.history.delete(state.store_id, state.revision, str(uuid4()), (removed,))
        self.call(values[-1])
        self.assertNotIn(removed, {row.identity for row in self.history.list_metadata()[1]})

    def test_known_self_keeps_originating_computer_reference(self):
        from custom_components.vestahome.publication_author import computer_actor

        value = self.payload(creator="self")
        result = self.call(value)
        self.assertEqual(
            computer_actor("alice"), self.history.read_projection()[2][result["canonical"]]
        )
