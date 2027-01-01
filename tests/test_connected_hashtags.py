"""Actual connected metadata storage, authority, bounded queries and original outcomes."""

import unittest
from contextlib import closing
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_database import LibraryStorageError
from tests.test_connected_library import CANDLE, ConnectedLibraryFixture


class ConnectedHashtagTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_download_metadata_uses_one_transaction_and_keeps_page_authority(self):
        visible = {self.create("alice", f"Batch board {index}")["id"] for index in range(65)}
        hidden = self.create("bob", "Private board", private=True)["id"]
        deleted = self.create("alice", "Deleted board")
        self.execute("alice", "delete", self.item_arguments(deleted))
        policy = self.request("alice", "policy")
        collection, generation = policy["collection"], policy["generation"]

        with (
            patch.object(
                self.repository.database, "_connect", wraps=self.repository.database._connect
            ) as connect,
            patch.object(
                LogicalMessage, "from_json", side_effect=AssertionError("Metadata decoded content")
            ),
        ):
            batch = self.request(
                "alice", "library_metadata", collection=collection, generation=generation
            )
        self.assertEqual(connect.call_count, 1)
        self.assertEqual(batch["format"], 2)
        self.assertNotIn("active_board_tags", batch)
        self.assertNotIn("deleted_board_tags", batch)
        query = dict(collection=collection, tags=[], match_all=True, trashed=False, limit=64)
        active = self.request("alice", "metadata_items", **query, cursor=None)
        self.assertEqual(active["generation"], generation)
        self.assertEqual(len(active["items"]), 64)
        trash = self.request("alice", "metadata_items", **(query | {"trashed": True}), cursor=None)
        self.assertEqual([row["id"] for row in trash["items"]], [deleted["id"]])
        tail = self.request("alice", "metadata_items", **query, cursor=active["next"])
        identities = {row["id"] for row in active["items"] + tail["items"]}
        self.assertEqual(identities, visible)
        self.assertNotIn(hidden, identities)
        self.assertIsNone(tail["next"])
        with self.assertRaisesRegex(LibraryError, "stale_tag_cursor"):
            self.request("bob", "metadata_items", **query, cursor=active["next"])

    def test_board_metadata_and_tag_pages_keep_product_and_visibility_in_scope(self):
        flagship = self.create("alice", "Tagged Flagship")
        self.tags("alice", flagship, ["NoteTag"])

        def write_note(command, arguments):
            intent = dict(
                product="Note", command=command, arguments=arguments, generation=self.generation()
            )
            prepared = self.request("alice", "prepare", **intent)
            return self.request(
                "alice", "execute", **intent, token=prepared["token"], confirmed=False
            )["references"][0]

        note_ids = []
        for name, private in (("Public Note", False), ("Private Note", True)):
            identity, revision = write_note(
                "create",
                dict(
                    name=name,
                    category_id=SAVED_CATEGORY_ID,
                    message=NoteMessage.blank().to_data(),
                    private=private,
                ),
            )
            note_ids.append(identity)
            write_note("set_tags", dict(identity=identity, revision=revision, tags=["NoteTag"]))
        policy = self.request("controller", "policy")
        collection = policy["collection"]
        query = dict(collection=collection, tags=[], match_all=True, trashed=False, limit=1)
        first = self.request("alice", "metadata_items", **query, product="Note", cursor=None)
        second = self.request(
            "alice", "metadata_items", **query, product="Note", cursor=first["next"]
        )
        self.assertEqual({row["id"] for row in first["items"] + second["items"]}, set(note_ids))
        for selector in ({}, {"product": "Flagship"}):
            with self.assertRaisesRegex(LibraryError, "stale_tag_cursor"):
                self.request("alice", "metadata_items", **query, **selector, cursor=first["next"])
        legacy = self.request("alice", "metadata_items", **query, cursor=None)
        self.assertEqual([row["id"] for row in legacy["items"]], [flagship["id"]])
        all_first = self.request("bob", "metadata_items", **query, product="All", cursor=None)
        all_second = self.request(
            "bob", "metadata_items", **query, product="All", cursor=all_first["next"]
        )
        self.assertEqual(
            {row["id"]: row["product"] for row in all_first["items"] + all_second["items"]},
            {flagship["id"]: "Flagship", note_ids[0]: "Note"},
        )
        self.assertIsNone(all_second["next"])
        for selector in ({}, {"product": "Flagship"}, {"product": "Note"}):
            with self.assertRaisesRegex(LibraryError, "stale_tag_cursor"):
                self.request("bob", "metadata_items", **query, **selector, cursor=all_first["next"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request(
                "bob", "metadata_get", collection=collection, product="All", identity=note_ids[1]
            )
        exact_all = self.request(
            "bob", "metadata_get", collection=collection, product="All", identity=note_ids[0]
        )
        self.assertEqual(exact_all["product"], "Note")
        all_tags = self.request(
            "bob",
            "metadata_tags",
            collection=collection,
            product="All",
            trashed=False,
            limit=10,
            cursor=None,
        )
        self.assertEqual(all_tags["tags"], [dict(key="notetag", display="NoteTag", count="2")])
        preview = self.request(
            "bob", "metadata_get", collection=collection, product="Note", identity=note_ids[0]
        )
        self.assertEqual(preview["tags"], ["NoteTag"])
        tags = self.request(
            "bob",
            "metadata_tags",
            collection=collection,
            product="Note",
            trashed=False,
            limit=10,
            cursor=None,
        )
        self.assertEqual(tags["tags"], [dict(key="notetag", display="NoteTag", count="1")])
        counts = self.request(
            "controller",
            "board_category_counts",
            collection=collection,
            policy_revision=policy["policy_revision"],
            product="Note",
        )
        self.assertEqual(counts["saved_active"], "2")

    def test_download_metadata_rejects_stale_foreign_and_extra_fields(self):
        policy = self.request("alice", "policy")
        args = dict(collection=policy["collection"], generation=policy["generation"])
        self.create("alice")
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            self.request("alice", "library_metadata", **args)
        with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
            self.request("alice", "library_metadata", **(args | {"collection": str(uuid4())}))
        with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
            self.request("alice", "library_metadata", **args, limit=1)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("controller", "library_metadata", **args)

    def test_metadata_pages_do_not_decode_messages_or_add_per_item_selects(self):
        for index in range(5):
            self.create("alice", f"Summary {index}")
        collection = self.request("alice", "policy")["collection"]
        original = self.repository.database._connect
        counts = []
        for limit in (1, 5):
            statements = []

            def connect(*args, _statements=statements, **kwargs):
                connection = original(*args, **kwargs)
                connection.set_trace_callback(_statements.append)
                return connection

            with (
                patch.object(self.repository.database, "_connect", side_effect=connect),
                patch.object(
                    LogicalMessage,
                    "from_json",
                    side_effect=AssertionError("Metadata decoded content"),
                ),
            ):
                page = self.request(
                    "alice",
                    "metadata_items",
                    collection=collection,
                    tags=[],
                    match_all=True,
                    trashed=False,
                    limit=limit,
                    cursor=None,
                )
                self.assertEqual(len(page["items"]), limit)
            counts.append(sum(sql.lstrip().upper().startswith("SELECT") for sql in statements))
        self.assertEqual(counts[0], counts[1])

    def test_metadata_validates_fields_and_full_reads_still_refuse_corrupt_content(self):
        board = self.create("alice")
        with closing(self.repository.database._connect(readonly=False)) as connection:
            connection.execute("UPDATE items SET payload='{}' WHERE id=?", (board["id"],))
        self.assertEqual(
            self.metadata("alice", "metadata_get", identity=board["id"])["id"], board["id"]
        )
        with self.assertRaises(LibraryStorageError):
            self.request("alice", "get", identity=board["id"])
        with self.assertRaises(LibraryStorageError):
            self.repository.validate_startup()
        with closing(self.repository.database._connect(readonly=False)) as connection:
            connection.execute("UPDATE items SET name_key=x'00' WHERE id=?", (board["id"],))
        with self.assertRaises(LibraryStorageError):
            self.metadata("alice", "metadata_get", identity=board["id"])

    def test_five_tag_any_all_empty_and_absent_filters(self):
        board = self.create("alice")
        tags = ["one", "two", "three", "four", "five"]
        self.tags("alice", board, tags)
        for values, match_all, count in (
            (tags, True, 1),
            (tags, False, 1),
            ([], True, 1),
            (["missing", "two"], False, 1),
            (["missing", "two"], True, 0),
            (["missing"], False, 0),
        ):
            with self.subTest(tags=values, match_all=match_all):
                page = self.metadata(
                    "alice",
                    "metadata_items",
                    tags=values,
                    match_all=match_all,
                    trashed=False,
                    limit=256,
                    cursor=None,
                )
                self.assertEqual(len(page["items"]), count)

    def metadata(self, actor, op, **values):
        return self.request(
            actor, op, collection=self.request(actor, "policy")["collection"], **values
        )

    def tags(self, actor, item, values):
        current = self.request(actor, "get", identity=item["id"])
        return self.execute(
            actor, "set_tags", self.item_arguments(current) | {"tags": values}, confirmed=True
        )

    def test_tag_permissions_follow_content_edit_roles_and_existing_privacy(self):
        public = self.create("alice")
        private = self.create("alice", "Private", private=True)
        self.tags("alice", public, ["#Straße", "work"])
        for actor in ("bob",):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.tags(actor, public, ["changed"])
        arguments = self.item_arguments(self.request("owner", "get", identity=public["id"])) | {
            "tags": ["owner"]
        }
        prepared, generation = self.prepare("owner", "set_tags", arguments)
        self.assertTrue(prepared["confirmation_required"])
        with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
            self.request(
                "owner",
                "execute",
                command="set_tags",
                arguments=arguments,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
            )
        self.tags("owner", public, ["owner"])
        self.assertEqual(
            self.metadata("alice", "metadata_get", identity=public["id"])["tags"], ["owner"]
        )
        self.tags("admin", public, ["approved"])
        self.assertEqual(
            self.metadata("bob", "metadata_get", identity=public["id"])["tags"], ["approved"]
        )
        for actor in ("bob", "owner", "admin"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.tags(actor, private, ["secret"])
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.metadata(actor, "metadata_get", identity=private["id"])
        with self.assertRaises(LibraryError):
            self.execute("admin", "set_tags", dict(identity=CANDLE, revision="1", tags=["bundle"]))
        self.repository.validate_startup()

    def test_trash_queries_follow_existing_content_visibility_without_tag_count_leaks(self):
        board = self.create("alice")
        self.tags("alice", board, ["Archive"])
        current = self.request("alice", "get", identity=board["id"])
        self.execute("alice", "delete", self.item_arguments(current))
        for actor in ("bob", "owner"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.metadata(actor, "metadata_get", identity=board["id"])
            self.assertEqual(
                self.metadata(actor, "metadata_tags", trashed=True, limit=10, cursor=None)["tags"],
                [],
            )
        self.assertEqual(
            self.metadata("admin", "metadata_tags", trashed=True, limit=10, cursor=None)["tags"][0][
                "count"
            ],
            "1",
        )

    def test_tags_survive_ordinary_edit_trash_restore_and_actual_backup(self):
        item = self.create()
        self.tags("alice", item, ["#Home", "Straße"])
        current = self.request("alice", "get", identity=item["id"])
        self.execute("alice", "rename", self.item_arguments(current) | {"name": "Renamed"})
        current = self.request("alice", "get", identity=item["id"])
        self.execute("alice", "delete", self.item_arguments(current))
        archived = self.metadata("alice", "metadata_get", identity=item["id"])
        self.assertEqual(archived["tags"], ["Home", "Straße"])
        self.assertFalse(archived["can_edit"])
        current = self.request("alice", "get", identity=item["id"])
        self.execute("alice", "restore", self.item_arguments(current))
        backup = self.directory / "backup.sqlite3"
        self.repository.backup(backup)
        self.repository = ConnectedLibraryRepository(backup, self.text)
        self.repository.validate_startup()
        self.assertEqual(
            self.metadata("alice", "metadata_get", identity=item["id"])["tags"], ["Home", "Straße"]
        )

    def test_exact_any_all_counts_and_cursor_authority_query_generation_binding(self):
        first = self.create("alice", "First")
        second = self.create("alice", "Second")
        private = self.create("alice", "Secret", private=True)
        self.tags("alice", first, ["red", "green"])
        self.tags("alice", second, ["RED"])
        self.tags("alice", private, ["hidden"])
        query = dict(trashed=False, limit=1, cursor=None, tags=["red"], match_all=True)
        page = self.metadata("alice", "metadata_items", **query)
        self.assertIsNotNone(page["next"])
        next_page = self.metadata("alice", "metadata_items", **(query | {"cursor": page["next"]}))
        self.assertEqual(
            {page["items"][0]["id"], next_page["items"][0]["id"]}, {first["id"], second["id"]}
        )
        with self.assertRaisesRegex(LibraryError, "stale_tag_cursor"):
            self.metadata("bob", "metadata_items", **(query | {"cursor": page["next"]}))
        with self.assertRaisesRegex(LibraryError, "stale_tag_cursor"):
            self.metadata(
                "alice", "metadata_items", **(query | {"cursor": page["next"], "match_all": False})
            )
        both = self.metadata(
            "alice", "metadata_items", **(query | {"limit": 10, "tags": ["red", "green"]})
        )
        self.assertEqual([value["id"] for value in both["items"]], [first["id"]])
        distinct = self.metadata("bob", "metadata_tags", trashed=False, limit=10, cursor=None)
        self.assertEqual(
            {value["key"]: value["count"] for value in distinct["tags"]}, {"green": "1", "red": "2"}
        )
        self.tags("alice", first, [])
        with self.assertRaisesRegex(LibraryError, "stale_tag_cursor"):
            self.metadata("alice", "metadata_items", **(query | {"cursor": page["next"]}))

    def test_retained_original_never_reapplies_tags_after_later_changes(self):
        item = self.create()
        arguments = self.item_arguments(item) | {"tags": ["first"]}
        prepared, generation = self.prepare("alice", "set_tags", arguments)
        original = self.request(
            "alice",
            "execute",
            command="set_tags",
            arguments=arguments,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        self.tags("alice", item, ["later"])
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), original)
        replay = self.request(
            "alice",
            "execute",
            command="set_tags",
            arguments=arguments,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        self.assertEqual(replay, original)
        self.assertEqual(
            self.metadata("alice", "metadata_get", identity=item["id"])["tags"], ["later"]
        )
        self.repository.validate_startup()

    def test_saved_copy_and_overwrite_archive_retain_exact_independent_tags(self):
        source = self.create("alice")
        self.tags("alice", source, ["Original"])
        current = self.request("alice", "get", identity=source["id"])
        copied = self.execute(
            "alice",
            "copy",
            self.item_arguments(current) | {"name": "Copy", "category_id": current["category_id"]},
        )
        copy_id = copied["references"][0][0]
        self.assertEqual(
            self.metadata("alice", "metadata_get", identity=copy_id)["tags"], ["Original"]
        )
        self.tags("alice", dict(id=copy_id), ["CopyOnly"])
        self.assertEqual(
            self.metadata("alice", "metadata_get", identity=source["id"])["tags"], ["Original"]
        )
        current = self.request("alice", "get", identity=source["id"])
        overwritten = self.execute(
            "owner",
            "overwrite",
            self.item_arguments(current) | {"message": self.message},
            confirmed=True,
        )
        self.assertEqual(
            self.metadata("alice", "metadata_get", identity=source["id"])["tags"], ["Original"]
        )
        self.assertEqual(
            self.metadata("alice", "metadata_get", identity=overwritten["references"][1][0])[
                "tags"
            ],
            ["Original"],
        )
        self.repository.validate_startup()
