"""Real saved-rotation SQL/wire admission, private sources and retained originals."""

import json
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.rotations import (
    BoardRotation,
    RotationEntry,
    RotationTiming,
    RotationTransition,
)
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from tests.test_connected_library import ConnectedLibraryFixture


class ConnectedRotationTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_native_deleted_recovery_flags_preserve_edit_denial_and_match_execution(self):
        value = self.save("alice", self.create())
        self.execute("alice", "rotation_delete", self.item_arguments(value))
        native = self.query("controller", "rotation_get", identity=value["id"])
        self.assertFalse(native["can_edit"])
        self.assertFalse(native["available"])
        self.assertTrue(native["can_restore"])
        self.assertTrue(native["can_purge"])
        summary = self.query("controller", "rotation_metadata", identity=value["id"])
        self.assertEqual(summary["can_restore"], native["can_restore"])
        self.assertEqual(summary["can_purge"], native["can_purge"])
        page = self.query(
            "controller",
            "rotation_items",
            trashed=True,
            tags=[],
            match_all=False,
            limit=100,
            cursor=None,
        )
        self.assertTrue(page["entries"][0]["can_restore"])
        portable = self.query("alice", "rotation_get", identity=value["id"])
        self.assertNotIn("can_restore", portable)
        self.assertNotIn("can_purge", portable)
        self.execute("controller", "rotation_restore", self.item_arguments(native))
        restored = self.query("controller", "rotation_get", identity=value["id"])
        self.assertFalse(restored["can_restore"])
        self.assertFalse(restored["can_purge"])
        self.execute("controller", "rotation_delete", self.item_arguments(restored))
        deleted = self.query("controller", "rotation_get", identity=value["id"])
        self.execute("controller", "rotation_purge", self.item_arguments(deleted))
        with self.assertRaisesRegex(LibraryError, "unknown_rotation"):
            self.query("controller", "rotation_get", identity=value["id"])

    def test_content_replacement_keeps_one_recovery_copy_on_original_replay(self):
        first, second = self.create(name="First source"), self.create(name="Second source")
        value = self.save("alice", first, tags=["Keep"])
        args = dict(
            identity=value["id"],
            revision=value["revision"],
            name=value["name"],
            category_id=ROOT_ID,
            definition=self.definition(second, second),
        )
        prepared, generation = self.prepare("alice", "rotation_save", args)
        request = dict(
            command="rotation_save",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        committed = self.request("alice", "execute", **request)
        self.assertEqual(self.request("alice", "execute", **request), committed)
        deleted = self.query(
            "alice", "rotation_items", trashed=True, tags=[], match_all=True, limit=100, cursor=None
        )["entries"]
        self.assertEqual(len(deleted), 1)
        archived = self.query("alice", "rotation_get", identity=deleted[0]["id"])
        self.assertNotEqual(archived["id"], value["id"])
        self.assertEqual(archived["definition"], value["definition"])
        self.assertEqual(archived["tags"], ["Keep"])
        self.assertTrue(archived["trashed"])
        active = self.query("alice", "rotation_get", identity=value["id"])
        self.assertEqual(active["definition"], args["definition"])
        self.repository.validate_startup()

    def test_color_field_save_is_refused_for_every_role_without_changing_existing_content(self):
        from custom_components.vestahome.domain.connected_access import COLOR_FIELD

        definition = rotation_json.to_data(
            BoardRotation(
                tuple(
                    RotationEntry(uuid4(), UUID(COLOR_FIELD), LogicalMessage.blank())
                    for _ in range(2)
                )
            )
        )
        valid = self.save("alice", self.create(), tags=["Keep"])
        for actor in ("alice", "owner", "admin", "controller"):
            args = dict(
                identity=str(uuid4()),
                revision="0",
                name="Forbidden",
                category_id=ROOT_ID,
                definition=definition,
            )
            with (
                self.subTest(actor=actor),
                self.assertRaisesRegex(LibraryError, "unavailable_rotation_source"),
            ):
                self.prepare(actor, "rotation_save", args)
        args = dict(
            identity=valid["id"],
            revision=valid["revision"],
            name=valid["name"],
            category_id=ROOT_ID,
            definition=definition,
        )
        with self.assertRaisesRegex(LibraryError, "unavailable_rotation_source"):
            self.prepare("alice", "rotation_save", args)
        self.assertEqual(self.query("alice", "rotation_get", identity=valid["id"]), valid)

    def test_retained_color_field_metadata_is_readable_but_never_available(self):
        from custom_components.vestahome import rotation_records
        from custom_components.vestahome.domain.connected_access import COLOR_FIELD
        from custom_components.vestahome.domain.hashtags import HashtagSet
        from custom_components.vestahome.domain.saved_rotation import SavedRotation

        access = self.authority.capture(self.actors["alice"])
        value = SavedRotation(
            str(uuid4()),
            "Retained",
            BoardRotation(
                tuple(
                    RotationEntry(uuid4(), UUID(COLOR_FIELD), LogicalMessage.blank())
                    for _ in range(2)
                )
            ),
            owner_group=access.principal.group,
            revision=1,
            tags=HashtagSet(["Keep"]),
        )

        def restore(catalog):
            # Trusted recovery storage deliberately accepts the retained payload.
            rotation_records.write(catalog.records, value, creator="alice", lineage=value.id)
            catalog.records.changed = True

        self.repository._transaction(restore, write=True, access=access, before_commit=access.check)
        point = self.query("alice", "rotation_get", identity=value.id)
        summary = self.query("alice", "rotation_metadata", identity=value.id)
        self.assertFalse(point["available"])
        self.assertFalse(summary["available"])
        self.assertEqual(point["tags"], ["Keep"])
        self.assertEqual(point["definition"], rotation_json.to_data(value.definition))

        def source_plan(catalog):
            from custom_components.vestahome.rotation_metadata import COLUMNS

            return catalog.connection.execute(
                "EXPLAIN QUERY PLAN SELECT " + COLUMNS + " FROM rotations r WHERE r.id=?",
                (value.id,),
            ).fetchall()

        plan = self.repository._transaction(source_plan, access=access)
        self.assertTrue(any("rotation_source_lookup" in row[3] for row in plan))
        self.repository.validate_startup()

    def test_new_save_rejects_one_occurrence_without_creating_a_definition(self):
        board = self.create()
        definition = self.definition(board)
        definition["entries"] = definition["entries"][:1]
        args = dict(
            identity=str(uuid4()),
            revision="0",
            name="One",
            category_id=ROOT_ID,
            definition=definition,
        )
        with self.assertRaisesRegex(LibraryError, "empty_rotation"):
            self.prepare("alice", "rotation_save", args)
        self.assertEqual(
            self.query("alice", "rotation_items", tags=[], match_all=True, limit=10, cursor=None)[
                "entries"
            ],
            [],
        )

    def test_metadata_summaries_match_full_read_without_decoding_messages(self):
        board = self.create()
        saved = self.save("alice", board, tags=["Summary"])
        expected = self.query("alice", "rotation_get", identity=saved["id"])
        expected.pop("definition")
        with patch.object(
            LogicalMessage, "from_json", side_effect=AssertionError("Summary decoded content")
        ):
            self.assertEqual(
                self.query("alice", "rotation_metadata", identity=saved["id"]), expected
            )
            page = self.query(
                "alice", "rotation_items", tags=["summary"], match_all=True, limit=10, cursor=None
            )
            self.assertEqual(page["entries"], [expected])

    def test_bundled_shadowing_is_not_source_deletion_but_explicit_hide_removes_membership(self):
        from tests.test_connected_library import CANDLE

        original = self.request("alice", "get", identity=CANDLE)
        value = self.save("alice", original, tags=["Keep"])
        review = self.request("owner", "review_original", identity=CANDLE)
        self.execute(
            "owner", "replace_original", dict(review=review, message=self.message), confirmed=True
        )
        value = self.query("alice", "rotation_get", identity=value["id"])
        self.assertTrue(value["available"])
        self.execute(
            "alice",
            "rotation_save",
            dict(
                identity=value["id"],
                revision=value["revision"],
                name=value["name"],
                category_id=ROOT_ID,
                definition=value["definition"],
            ),
        )
        # A genuinely removed bundled source is independent from a saved shadow.
        second = "b34fa6e0-4d76-4fcb-9f82-51dad74b0003"
        public = self.request("alice", "get", identity=second)
        removed = self.save("alice", public, tags=["Retained"], name="Deleted source")
        current = self.request("owner", "get", identity=second)
        self.execute(
            "owner",
            "hide_original",
            dict(identity=second, revision=current["revision"], generation=self.generation()),
            confirmed=True,
        )
        after = self.query("alice", "rotation_get", identity=removed["id"])
        self.assertFalse(after["available"])
        self.assertEqual(after["tags"], ["Retained"])
        self.repository.validate_startup()

    def test_rotation_category_filter_and_cursor_are_exact_and_scoped(self):
        board = self.create()
        for name in ("One", "Two"):
            self.save("alice", board, name=name)
        request = dict(tags=[], match_all=True, limit=1, cursor=None, category_id=ROOT_ID)
        page = self.query("alice", "rotation_items", **request)
        self.assertIsNotNone(page["next"])
        with self.assertRaisesRegex(LibraryError, "stale_rotation_cursor"):
            self.query(
                "alice",
                "rotation_items",
                **(request | {"category_id": str(uuid4()), "cursor": page["next"]}),
            )
        self.assertEqual(
            self.query("alice", "rotation_items", **(request | {"category_id": str(uuid4())}))[
                "entries"
            ],
            [],
        )

    def test_rotation_category_lifecycle_rejects_cycles_and_preserves_trashed_definitions(self):
        parent, child = str(uuid4()), str(uuid4())
        self.execute(
            "alice", "rotation_add_category", dict(identity=parent, name="Parent", parent=ROOT_ID)
        )
        for actor in ("alice", "owner"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.prepare(
                    actor,
                    "rotation_update_category",
                    dict(identity=parent, name="Changed", parent=ROOT_ID, revision="1"),
                )
        self.execute(
            "admin", "rotation_add_category", dict(identity=child, name="Child", parent=parent)
        )
        generation = self.generation()
        with self.assertRaisesRegex(LibraryError, "invalid_category_tree"):
            self.prepare(
                "admin",
                "rotation_update_category",
                dict(identity=parent, name="Parent", parent=child, revision="1"),
            )
        self.assertEqual(self.generation(), generation)
        self.execute(
            "admin",
            "rotation_update_category",
            dict(identity=child, name="Renamed", parent=parent, revision="1"),
        )
        value = self.save("admin", self.create("admin"), tags=["Keep"])
        self.execute(
            "admin",
            "rotation_save",
            dict(
                identity=value["id"],
                revision=value["revision"],
                name=value["name"],
                category_id=parent,
                definition=value["definition"],
            ),
        )
        value = self.query("admin", "rotation_get", identity=value["id"])
        self.execute("admin", "rotation_delete", self.item_arguments(value))
        self.execute("admin", "rotation_delete_category", dict(identity=parent, revision="1"))
        value = self.query("admin", "rotation_get", identity=value["id"])
        self.assertTrue(value["trashed"])
        self.assertEqual(value["category_id"], ROOT_ID)
        self.assertEqual(value["tags"], ["Keep"])
        categories = self.query("admin", "rotation_categories", limit=10, cursor=None)["entries"]
        self.assertEqual({entry["id"] for entry in categories}, {ROOT_ID, child})
        self.assertEqual(
            next(entry for entry in categories if entry["id"] == child)["parent"], ROOT_ID
        )
        with self.assertRaisesRegex(LibraryError, "protected_name"):
            self.prepare("admin", "rotation_delete_category", dict(identity=ROOT_ID, revision="1"))
        with self.assertRaisesRegex(LibraryError, "duplicate_category"):
            self.prepare(
                "admin",
                "rotation_add_category",
                dict(identity=str(uuid4()), name="RENAMED", parent=ROOT_ID),
            )
        self.repository.validate_startup()

    def test_category_removal_cannot_modify_another_groups_private_rotation(self):
        category = str(uuid4())
        self.execute(
            "admin",
            "rotation_add_category",
            dict(identity=category, name="Shared folder", parent=ROOT_ID),
        )
        value = self.save("alice", self.create(private=True), tags=["Private"])
        self.execute(
            "alice",
            "rotation_save",
            dict(
                identity=value["id"],
                revision=value["revision"],
                name=value["name"],
                category_id=category,
                definition=value["definition"],
            ),
        )
        generation = self.generation()
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("admin", "rotation_delete_category", dict(identity=category, revision="1"))
        self.assertEqual(self.generation(), generation)
        self.assertEqual(
            self.query("alice", "rotation_get", identity=value["id"])["category_id"], category
        )

    def test_trash_restore_collision_and_purge_preserve_originals_without_replaying(self):
        board = self.create()
        value = self.save("alice", board, board, tags=["Keep"], name="Reusable")
        arguments = self.item_arguments(value)
        prepared, generation = self.prepare("alice", "rotation_delete", arguments)
        outcome = self.request(
            "alice",
            "execute",
            command="rotation_delete",
            arguments=arguments,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        deleted = self.query("alice", "rotation_get", identity=value["id"])
        self.assertTrue(deleted["trashed"])
        self.assertFalse(deleted["available"])
        self.assertFalse(deleted["can_edit"])
        self.assertEqual(deleted["tags"], ["Keep"])
        self.assertEqual(deleted["definition"], value["definition"])
        for actor in ("bob", "owner"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.query(actor, "rotation_get", identity=value["id"])
            self.assertEqual(
                self.query(actor, "rotation_tags", trashed=True, limit=10, cursor=None)["entries"],
                [],
            )
        self.assertEqual(
            self.query("admin", "rotation_tags", trashed=True, limit=10, cursor=None)["entries"][0][
                "count"
            ],
            "1",
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.retag("alice", deleted, ["No"])
        self.save("alice", board, name="Reusable")
        self.execute("alice", "rotation_restore", self.item_arguments(deleted))
        restored = self.query("alice", "rotation_get", identity=value["id"])
        self.assertEqual(restored["name"], "Reusable (restored 1)")
        self.assertEqual(restored["tags"], ["Keep"])
        self.assertEqual(restored["definition"], value["definition"])
        self.assertTrue(restored["available"])
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), outcome)
        self.execute("alice", "rotation_delete", self.item_arguments(restored))
        deleted = self.query("alice", "rotation_get", identity=value["id"])
        self.execute("alice", "rotation_purge", self.item_arguments(deleted))
        with self.assertRaisesRegex(LibraryError, "unknown_rotation"):
            self.query("alice", "rotation_get", identity=value["id"])
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), outcome)
        self.repository.validate_startup()
        backup = self.directory / "lifecycle.sqlite3"
        self.repository.backup(backup)
        self.repository = ConnectedLibraryRepository(backup, self.text)
        self.repository.validate_startup()
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), outcome)

    def test_private_trash_and_lifecycle_cursors_do_not_leak_or_cross_scopes(self):
        board = self.create(private=True)
        values = [self.save("alice", board, tags=["Secret"], name=name) for name in ("One", "Two")]
        for value in values:
            self.execute("alice", "rotation_delete", self.item_arguments(value))
        query = dict(tags=[], match_all=True, trashed=True, limit=1, cursor=None)
        page = self.query("alice", "rotation_items", **query)
        self.assertIsNotNone(page["next"])
        with self.assertRaisesRegex(LibraryError, "stale_rotation_cursor"):
            self.query(
                "alice", "rotation_items", **(query | {"trashed": False, "cursor": page["next"]})
            )
        for actor in ("bob", "owner", "admin"):
            self.assertEqual(self.query(actor, "rotation_items", **query)["entries"], [])
            self.assertEqual(
                self.query(actor, "rotation_tags", trashed=True, limit=10, cursor=None)["entries"],
                [],
            )
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.query(actor, "rotation_get", identity=values[0]["id"])

    def test_definition_save_preserves_current_tags_and_explicit_tag_edit_clears(self):
        board = self.create()
        value = self.save("alice", board, tags=["Original"])
        self.retag("alice", value, ["Current"])
        current = self.query("alice", "rotation_get", identity=value["id"])
        self.execute(
            "alice",
            "rotation_save",
            dict(
                identity=current["id"],
                revision=current["revision"],
                name="Edited",
                category_id=ROOT_ID,
                definition=current["definition"],
                tags=[],
            ),
        )
        current = self.query("alice", "rotation_get", identity=value["id"])
        self.assertEqual(current["tags"], ["Current"])
        self.retag("alice", current, [])
        self.assertEqual(self.query("alice", "rotation_get", identity=value["id"])["tags"], [])

    def test_names_collide_only_within_the_same_rotation_ownership_namespace(self):
        board = self.create()
        first = self.save("alice", board, name="Café")
        generation = self.generation()
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.save("alice", board, name="CAFÉ")
        self.assertEqual(self.generation(), generation)
        peer = self.save("bob", board, name="CAFÉ")
        self.assertNotEqual(peer["id"], first["id"])
        self.assertEqual(self.query("alice", "rotation_get", identity=first["id"])["name"], "Café")
        self.repository.validate_startup()

    def query(self, actor, op, **values):
        return self.request(
            actor, op, collection=self.request(actor, "policy")["collection"], **values
        )

    def definition(self, *boards):
        if len(boards) == 1:
            boards = (*boards, *boards)
        return rotation_json.to_data(
            BoardRotation(
                tuple(
                    RotationEntry(
                        uuid4(),
                        UUID(board["id"]),
                        LogicalMessage.from_json(json.dumps(board["message"])),
                        RotationTransition("row", 75, 2) if index == 0 else None,
                    )
                    for index, board in enumerate(boards)
                ),
                RotationTiming(2, 10),
            )
        )

    def save(self, actor, *boards, tags=None, name="Synthetic rotation"):
        if len(boards) == 1:
            boards = (*boards, *boards)
        identity = str(uuid4())
        args = dict(
            identity=identity,
            revision="0",
            name=name,
            category_id=ROOT_ID,
            definition=self.definition(*boards),
        )
        if tags is not None:
            args["tags"] = tags
        self.execute(actor, "rotation_save", args)
        return self.query(actor, "rotation_get", identity=identity)

    def retag(self, actor, value, tags, *, confirmed=False):
        return self.execute(
            actor,
            "rotation_set_tags",
            dict(identity=value["id"], revision=value["revision"], tags=tags),
            confirmed=confirmed,
        )

    def test_saved_rotation_preserves_occurrence_order_transitions_and_independent_tags(self):
        board = self.create()
        rotation = self.save("alice", board, board, tags=["RotationOnly", "Straße"])
        self.assertEqual(
            [entry["board"] for entry in rotation["definition"]["entries"]],
            [board["id"], board["id"]],
        )
        self.assertEqual(rotation["definition"]["entries"][0]["transition"]["strategy"], "row")
        self.assertIsNone(rotation["definition"]["entries"][1]["transition"])
        metadata = self.query("alice", "rotation_metadata", identity=rotation["id"])
        self.assertNotIn("definition", metadata)
        self.assertEqual(metadata["tags"], ["RotationOnly", "Straße"])
        self.repository.validate_startup()
        backup = self.directory / "rotation-backup.sqlite3"
        self.repository.backup(backup)
        self.repository = ConnectedLibraryRepository(backup, self.text)
        self.repository.validate_startup()
        self.assertEqual(self.query("alice", "rotation_get", identity=rotation["id"]), rotation)

    def test_private_sources_and_tag_edit_roles_reuse_content_permissions(self):
        public = self.create("alice")
        private = self.create("alice", "Secret", private=True)
        rotation = self.save("alice", public, tags=["Public"])
        private_rotation = self.save("alice", private, name="Private rotation")
        self.assertTrue(private_rotation["private"])
        for actor in ("bob", "owner", "admin"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.save(actor, private)
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.query(actor, "rotation_get", identity=private_rotation["id"])
        self.execute(
            "controller",
            "rotation_save",
            dict(
                identity=private_rotation["id"],
                revision=private_rotation["revision"],
                name="Reviewed private rotation",
                category_id=ROOT_ID,
                definition=private_rotation["definition"],
            ),
            confirmed=True,
        )
        reviewed = self.query("controller", "rotation_get", identity=private_rotation["id"])
        self.assertEqual(reviewed["name"], "Reviewed private rotation")
        self.assertEqual(reviewed["ownership"], private_rotation["ownership"])
        self.assertFalse(reviewed["available"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.retag("bob", rotation, ["No"])
        args = dict(identity=rotation["id"], revision=rotation["revision"], tags=["Owner"])
        prepared, generation = self.prepare("owner", "rotation_set_tags", args)
        self.assertTrue(prepared["confirmation_required"])
        with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
            self.request(
                "owner",
                "execute",
                command="rotation_set_tags",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
            )
        self.request(
            "owner",
            "execute",
            command="rotation_set_tags",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=True,
        )
        current = self.query("admin", "rotation_get", identity=rotation["id"])
        self.retag("admin", current, ["Admin"], confirmed=True)
        self.assertEqual(
            self.query("alice", "rotation_get", identity=rotation["id"])["tags"], ["Admin"]
        )

    def test_owner_cannot_put_its_private_source_into_another_groups_rotation(self):
        public = self.create("alice")
        rotation = self.save("alice", public)
        private = self.create("owner", "Owner private", private=True)
        args = dict(
            identity=rotation["id"],
            revision=rotation["revision"],
            name=rotation["name"],
            category_id=ROOT_ID,
            definition=self.definition(private),
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("owner", "rotation_save", args)

    def test_source_delete_removes_every_occurrence_without_dropping_tags_or_private_floor(self):
        board = self.create(private=True)
        rotation = self.save("alice", board, board, tags=["Keep"])
        self.execute("alice", "delete", self.item_arguments(board))
        empty = self.query("alice", "rotation_get", identity=rotation["id"])
        self.assertFalse(empty["available"])
        self.assertEqual(empty["definition"]["entries"], [])
        self.assertTrue(empty["private"])
        self.assertEqual(empty["tags"], ["Keep"])
        args = dict(
            identity=empty["id"],
            revision=empty["revision"],
            name=empty["name"],
            category_id=ROOT_ID,
            definition=empty["definition"],
        )
        with self.assertRaisesRegex(LibraryError, "empty_rotation"):
            self.prepare("alice", "rotation_save", args)
        self.repository.validate_startup()

    def test_private_tightening_updates_own_rotation_and_removes_foreign_membership_atomically(
        self,
    ):
        board = self.create()
        own = self.save("alice", board, tags=["Own"])
        peer = self.save("bob", board, tags=["Peer"])
        self.execute("alice", "set_privacy", self.item_arguments(board) | {"private": True})
        self.assertTrue(self.query("alice", "rotation_get", identity=own["id"])["private"])
        self.assertFalse(self.query("bob", "rotation_get", identity=peer["id"])["available"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.query("bob", "rotation_get", identity=own["id"])
        self.repository.validate_startup()

    def test_exact_tag_queries_hide_private_tags_and_bind_cursors(self):
        board = self.create()
        first = self.save("alice", board, tags=["red", "green"], name="First")
        second = self.save("alice", board, tags=["red"], name="Second")
        self.save(
            "alice", self.create("alice", "Secret", private=True), tags=["hidden"], name="Hidden"
        )
        query = dict(tags=["RED"], match_all=True, limit=1, cursor=None)
        page = self.query("alice", "rotation_items", **query)
        next_page = self.query("alice", "rotation_items", **(query | {"cursor": page["next"]}))
        self.assertEqual(
            {page["entries"][0]["id"], next_page["entries"][0]["id"]}, {first["id"], second["id"]}
        )
        with self.assertRaisesRegex(LibraryError, "stale_rotation_cursor"):
            self.query("bob", "rotation_items", **(query | {"cursor": page["next"]}))
        counts = self.query("bob", "rotation_tags", limit=20, cursor=None)
        self.assertEqual(
            {value["key"]: value["count"] for value in counts["entries"]},
            {"green": "1", "red": "2"},
        )

    def test_original_replay_after_retag_returns_old_outcome_without_reapplying_metadata(self):
        board = self.create()
        identity = str(uuid4())
        args = dict(
            identity=identity,
            revision="0",
            name="Original",
            category_id=ROOT_ID,
            definition=self.definition(board),
            tags=["First"],
        )
        prepared, generation = self.prepare("alice", "rotation_save", args)
        original = self.request(
            "alice",
            "execute",
            command="rotation_save",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        value = self.query("alice", "rotation_get", identity=identity)
        self.retag("alice", value, ["Later"])
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), original)
        self.assertEqual(
            self.request(
                "alice",
                "execute",
                command="rotation_save",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
            ),
            original,
        )
        self.assertEqual(self.query("alice", "rotation_get", identity=identity)["tags"], ["Later"])
        self.repository.validate_startup()
