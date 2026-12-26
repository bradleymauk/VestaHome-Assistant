"""Actual metadata merge: strict separate format, canonical references and original-only replay."""

import json
import unittest
from uuid import UUID, uuid4

from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.domain.hashtags import HashtagSet
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID, SavedRotation
from custom_components.vestahome.owned_merge import board
from tests.test_connected_library import ConnectedLibraryFixture, Fence


class MetadataMergeTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_canonical_remapping_cannot_hide_a_forbidden_color_field_source(self):
        from unittest.mock import patch

        from custom_components.vestahome.domain.connected_access import COLOR_FIELD

        identity = str(uuid4())
        incoming = self.payload(
            "rotation", self.rotation(identity, str(uuid4())), identity=identity
        )

        def association(_catalog, _request, kind, _identity):
            return (COLOR_FIELD,) if kind == "board" else None

        with patch(
            "custom_components.vestahome.owned_merge_rotations.association", side_effect=association
        ):
            result = self.call(incoming)
        self.assertEqual((result["state"], result["reason"]), ("held", "merge_rotation_source"))

    def test_color_field_rotation_import_is_held_and_exact_original_never_replays_it(self):
        from custom_components.vestahome.domain.connected_access import COLOR_FIELD

        identity = str(uuid4())
        incoming = self.payload(
            "rotation", self.rotation(identity, COLOR_FIELD, tags=["Keep"]), identity=identity
        )
        original = json.dumps(incoming["entry"], sort_keys=True)
        result = self.call(incoming)
        self.assertEqual((result["state"], result["reason"]), ("held", "merge_rotation_source"))
        self.assertEqual(self.call(incoming), result)
        self.assertEqual(json.dumps(incoming["entry"], sort_keys=True), original)
        self.repository.validate_startup()

    def test_malformed_metadata_is_a_redacted_protocol_refusal(self):
        cases = [
            self.payload("board", self.entry(tags=["a", "b", "c", "d", "e", "f"])),
            self.payload("rotation", {"version": 999}),
            self.payload("rotation_category", {"name": "", "parent": str(ROOT_ID)}),
            self.payload("rotation_retired", {"name": "unexpected"}),
        ]
        for value in cases:
            with self.subTest(kind=value["kind"]):
                with self.assertRaises(LibraryError):
                    self.call(value)
        self.repository.validate_startup()

    def payload(self, kind, entry, source=None, identity=None):
        return dict(
            version=2,
            op="merge_metadata_apply",
            collection=self.request("alice", "policy")["collection"],
            source=source or str(uuid4()),
            kind=kind,
            identity=identity or str(uuid4()),
            operation=str(uuid4()),
            entry=entry,
        )

    def call(self, payload, actor="alice"):
        captured = dispatch(
            self.repository, self.authority, self.actors[actor], json.dumps(payload), Fence()
        )
        return board(self.repository, captured.access, captured.request, Fence().claim)

    def entry(self, name="Incoming", tags=None):
        return dict(
            name=name,
            category="Saved",
            category_origin=None,
            captured_utc="2026-10-01T12:00:00.0000000Z",
            deleted=False,
            deleted_utc=None,
            creator="self",
            message=self.message,
            tags=tags or [],
        )

    def rotation(self, identity, source, *, name="Rotation", tags=None, private=False, frame=None):
        frame = LogicalMessage.blank() if frame is None else frame
        return json.loads(
            SavedRotation(
                identity,
                name,
                BoardRotation((RotationEntry(uuid4(), UUID(source), frame),)),
                tags=HashtagSet(tags or []),
                private=private,
            ).to_json()
        )

    def test_rotation_merge_allocates_names_and_remaps_sources_within_product(self):
        source = str(uuid4())
        originals = []
        allocations = {}
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            incoming = self.payload(
                "board", self.entry(name=product) | {"message": encode(frame)}, source=source
            )
            canonical = self.call(incoming)["canonical"]
            names = allocations[product] = []
            for _ in range(2):
                identity = str(uuid4())
                entry = self.rotation(identity, incoming["identity"], frame=frame)
                payload = self.payload("rotation", entry, source=source, identity=identity)
                result = self.call(payload)
                self.assertEqual(result["state"], "committed")
                names.append(result["name"])
                stored = self.request(
                    "alice",
                    "rotation_get",
                    collection=payload["collection"],
                    identity=result["canonical"],
                    product=product,
                )
                self.assertEqual(stored["name"], result["name"])
                self.assertEqual(stored["definition"]["entries"][0]["board"], canonical)
                original = {key: value for key, value in payload.items() if key != "entry"}
                originals.append((original | {"op": "merge_metadata_original"}, result))
            self.assertEqual(names[0], "Rotation")
            self.assertNotEqual(names[0], names[1])
        self.assertEqual(allocations["Note"], allocations["Flagship"])
        self.repository.validate_startup()
        generation = self.generation()
        for request, receipt in originals:
            self.assertEqual(self.call(request), receipt)
        self.assertEqual(self.generation(), generation)

    def test_rotation_merge_cannot_use_a_canonical_board_from_the_other_product(self):
        source = str(uuid4())
        board_entry = self.payload("board", self.entry(), source=source)
        self.call(board_entry)
        identity = str(uuid4())
        entry = self.rotation(identity, board_entry["identity"], frame=NoteMessage.blank())
        payload = self.payload("rotation", entry, source=source, identity=identity)
        result = self.call(payload)
        self.assertEqual((result["state"], result["reason"]), ("held", "merge_rotation_source"))
        self.assertIsNone(result["canonical"])
        self.assertEqual(self.call(payload), result)

    def test_tags_survive_name_collision_and_exact_origin_replay_preserves_later_edit(self):
        first = self.payload("board", self.entry(tags=["Straße", "Board"]))
        committed = self.call(first)
        other = self.call(self.payload("board", self.entry(tags=["Other"])))
        self.assertNotEqual(committed["name"], other["name"])
        current = self.request("alice", "get", identity=committed["canonical"])
        self.execute("alice", "set_tags", self.item_arguments(current) | {"tags": ["Later"]})
        self.assertEqual(self.call(first), committed)
        read = dict(first)
        read.pop("entry")
        read["op"] = "merge_metadata_original"
        self.assertEqual(self.call(read), committed)
        fresh = first | {"operation": str(uuid4()), "entry": self.entry(tags=["Replacement"])}
        self.assertEqual(self.call(fresh)["canonical"], committed["canonical"])
        metadata = self.request(
            "alice", "metadata_get", collection=first["collection"], identity=committed["canonical"]
        )
        self.assertEqual(metadata["tags"], ["Later"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.call(first, "bob")
        legacy = first | {"op": "merge_apply", "operation": str(uuid4())}
        with self.assertRaises(LibraryError):
            self.call(legacy)
        self.repository.validate_startup()

    def test_rotation_remaps_sources_and_retains_tags_private_floor_and_original(self):
        source = str(uuid4())
        incoming = self.payload("board", self.entry(tags=["BoardOnly"]), source=source)
        canonical = self.call(incoming)["canonical"]
        identity = str(uuid4())
        value = self.payload(
            "rotation",
            self.rotation(identity, incoming["identity"], tags=["RotationOnly"], private=True),
            source=source,
            identity=identity,
        )
        result = self.call(value)
        stored = self.request(
            "alice", "rotation_get", collection=value["collection"], identity=result["canonical"]
        )
        self.assertEqual(stored["definition"]["entries"][0]["board"], canonical)
        self.assertEqual(stored["tags"], ["RotationOnly"])
        self.assertTrue(stored["private"])
        self.execute(
            "alice", "rotation_set_tags", self.item_arguments(stored) | {"tags": ["Later"]}
        )
        self.assertEqual(self.call(value), result)
        self.assertEqual(
            self.request(
                "alice",
                "rotation_get",
                collection=value["collection"],
                identity=result["canonical"],
            )["tags"],
            ["Later"],
        )
        self.repository.validate_startup()

    def test_missing_source_is_held_without_creating_rotation_or_losing_input(self):
        identity = str(uuid4())
        value = self.payload(
            "rotation", self.rotation(identity, str(uuid4()), tags=["Keep"]), identity=identity
        )
        result = self.call(value)
        self.assertEqual((result["state"], result["reason"]), ("held", "merge_rotation_source"))
        self.assertEqual(
            self.request(
                "alice",
                "rotation_items",
                collection=value["collection"],
                limit=10,
                cursor=None,
                tags=[],
                match_all=True,
            )["entries"],
            [],
        )
        self.assertEqual(self.call(value), result)

    def test_retired_source_identity_cannot_resurrect_after_backup_or_new_operation(self):
        identity, source = str(uuid4()), str(uuid4())
        retirement = self.payload(
            "rotation_retired", {"name": "rotation"}, source=source, identity=identity
        )
        retired = self.call(retirement)
        incoming = self.payload(
            "rotation", self.rotation(identity, str(uuid4())), source=source, identity=identity
        )
        self.assertEqual(self.call(incoming)["canonical"], retired["canonical"])
        self.repository.validate_startup()
        from custom_components.vestahome.connected_library_repository import (
            ConnectedLibraryRepository,
        )

        path = self.directory / "backup.sqlite3"
        self.repository.backup(path)
        self.repository = ConnectedLibraryRepository(path, self.text)
        self.repository.validate_startup()
        self.assertEqual(
            self.call(incoming | {"operation": str(uuid4())})["canonical"], retired["canonical"]
        )

    def test_rotation_categories_merge_by_parent_and_case_insensitive_name(self):
        source, one, two = str(uuid4()), str(uuid4()), str(uuid4())
        first = self.payload(
            "rotation_category", dict(name="Café", parent=ROOT_ID), source=source, identity=one
        )
        result = self.call(first, "admin")
        second = self.payload(
            "rotation_category", dict(name="CAFÉ", parent=ROOT_ID), source=source, identity=two
        )
        self.assertEqual(self.call(second, "admin")["canonical"], result["canonical"])
        child = self.payload("rotation_category", dict(name="Child", parent=one), source=source)
        nested = self.call(child, "admin")
        categories = self.request(
            "admin", "rotation_categories", collection=first["collection"], limit=10, cursor=None
        )["entries"]
        self.assertEqual(
            next(row for row in categories if row["id"] == nested["canonical"])["parent"],
            result["canonical"],
        )
        self.repository.validate_startup()
