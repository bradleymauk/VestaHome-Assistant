"""Real role-bound schema-seven transactions using disposable synthetic stores."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.library_service import _dispatch

ROOT = Path(__file__).resolve().parents[1]
CANDLE = "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"


def live():
    """Synthetic live-management fence, never HA or a device."""


class Fence:
    def claim(self):
        live()


class ConnectedLibraryFixture:
    def execute_with_delta(self, actor, command, arguments, *, confirmed=False):
        prepared, generation = self.prepare(actor, command, arguments)
        return self.request(
            actor,
            "execute",
            command=command,
            arguments=arguments,
            generation=generation,
            token=prepared["token"],
            confirmed=confirmed,
            delta=1,
        )

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.text = (ROOT / "custom_components/vestahome/graphic-catalog-v1.json").read_text(
            encoding="utf-8"
        )
        self.repository = ConnectedLibraryRepository(self.directory / "library.sqlite3", self.text)
        self.repository.create_fresh()
        self.repository.validate_startup()
        self.roles = ConnectedRoleStore(self.directory / "roles.json")
        self.actors = {}

        # Library tests start from one complete authority image. Enrollment,
        # approval and role-transition persistence have separate role-store tests.
        def seed(value):
            for client, role in (
                ("alice", "User"),
                ("bob", "User"),
                ("owner", "Owner"),
                ("admin", "Admin"),
            ):
                group = str(uuid4())
                value["groups"][group] = role
                value["computers"][client] = dict(
                    user="user_" + client, token="token_" + client, group=group, approved=True
                )
                self.actors[client] = ServerActor(client, "user_" + client, "token_" + client)

        self.roles.change(0, seed, live)
        self.actors["controller"] = ServerActor(None, "ha_admin", "ha_browser", True)
        self.authority = ConnectedAuthority(self.roles)
        self.message = json.loads(LogicalMessage.blank().to_json())

    def request(self, actor, op, **values):
        if op in {"prepare", "execute", "quiet_hours_update"} and "collection" not in values:
            values["collection"] = self.request(actor, "policy")["collection"]
        payload = json.dumps(dict(version=2, op=op, **values))
        return json.loads(
            dispatch(self.repository, self.authority, self.actors[actor], payload, Fence())
        )["result"]

    def generation(self):
        return self.request("alice", "policy")["generation"]

    def prepare(self, actor, command, arguments):
        generation = self.generation()
        return self.request(
            actor, "prepare", command=command, arguments=arguments, generation=generation
        ), generation

    def execute(self, actor, command, arguments, *, confirmed=False):
        prepared, generation = self.prepare(actor, command, arguments)
        return self.request(
            actor,
            "execute",
            command=command,
            arguments=arguments,
            generation=generation,
            token=prepared["token"],
            confirmed=confirmed,
        )

    def create(self, actor="alice", name="My board", private=False):
        result = self.execute(
            actor,
            "create",
            dict(name=name, category_id=SAVED_CATEGORY_ID, message=self.message, private=private),
        )
        return self.request(actor, "get", identity=result["references"][0][0])

    def item_arguments(self, item):
        return dict(identity=item["id"], revision=item["revision"])


class ConnectedLibraryTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_browser_active_counts_are_atomic_visibility_filtered_and_policy_bound(self):
        first = self.create(name="First")
        self.create(name="Second", private=True)
        destination = self.execute("alice", "add_category", {"name": "Move destination"})[
            "references"
        ][0][0]
        policy = self.request("controller", "policy")
        binding = {key: policy[key] for key in ("collection", "policy_revision")}

        def read():
            counts = self.request("controller", "board_category_counts", **binding)
            page = self.request("controller", "categories", presentation=True, limit=64)
            self.assertEqual(counts["generation"], page["generation"])
            self.assertEqual(counts["active"], page["counts"]["active"])
            self.assertEqual(counts["saved_active"], page["counts"]["saved_active"])
            self.assertEqual(
                counts["entries"], {row["id"]: row["active_count"] for row in page["entries"]}
            )
            return counts

        before = read()
        receipt = self.execute(
            "alice", "move", self.item_arguments(first) | {"category_id": destination}
        )
        between = read()
        self.assertEqual(between["generation"], receipt["generation"])
        self.assertEqual(int(between["saved_active"]), int(before["saved_active"]) - 1)
        self.assertEqual(int(between["entries"][destination]), 1)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "board_category_counts", **binding)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request(
                "controller", "board_category_counts", **(binding | {"collection": str(uuid4())})
            )
        roles = self.roles.read()
        self.roles.set_role(
            roles["revision"], roles["computers"]["alice"]["group"], "Owner", before_commit=live
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("controller", "board_category_counts", **binding)

    def test_saved_move_policy_fence_rejects_changed_role_before_and_after_prepare(self):
        item = self.create()
        folder = self.execute("alice", "add_category", {"name": "Move destination"})
        args = self.item_arguments(item) | {"category_id": folder["references"][0][0]}
        policy = self.request("alice", "policy")
        request = dict(
            command="move",
            arguments=args,
            collection=policy["collection"],
            generation=policy["generation"],
        )
        prepared = self.request(
            "alice", "prepare", **request, policy_revision=policy["policy_revision"]
        )
        value = self.roles.read()
        group = value["computers"]["alice"]["group"]
        self.roles.set_role(value["revision"], group, "Owner", before_commit=live)
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            self.request("alice", "prepare", **request, policy_revision=policy["policy_revision"])
        self.assertEqual(
            self.request(
                "alice",
                "prepare",
                **request,
                policy_revision=policy["policy_revision"],
                rejections=2,
            ),
            {"rejection": "connected_policy_changed"},
        )
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            self.request("alice", "execute", **request, token=prepared["token"], confirmed=False)
        self.assertIsNone(self.request("alice", "reconcile", token=prepared["token"]))
        self.assertEqual(
            self.request("alice", "get", identity=item["id"])["revision"], item["revision"]
        )

    def test_saved_board_batch_soft_delete_projects_55_compact_rows_and_preserves_survivor(self):
        survivor = self.create(name="Keep me")
        boards = [self.create(name=f"Delete test {index}") for index in range(55)]
        args = {"identities": [board["id"] for board in boards], "generation": self.generation()}
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("bob", "delete_selected", args)
        result = self.execute_with_delta("alice", "delete_selected", args)
        self.assertEqual(result["affected"], 55)
        self.assertEqual(result["references"], [])
        self.assertEqual(int(result["generation"]), int(args["generation"]) + 1)
        rows = result["delta"]["entries"]
        self.assertEqual([row["id"] for row in rows], args["identities"])
        self.assertTrue(
            all(set(row) == {"id", "revision", "deleted_utc", "position"} for row in rows)
        )
        self.assertEqual(
            [int(row["revision"]) for row in rows], [int(row["revision"]) + 1 for row in boards]
        )
        self.assertFalse(self.request("alice", "get", identity=survivor["id"])["trashed"])

    def test_oversized_board_restore_delta_keeps_the_committed_receipt(self):
        board = self.create()
        self.execute("alice", "delete", self.item_arguments(board))
        args = {"identities": [board["id"]], "generation": self.generation()}
        with patch("custom_components.vestahome.connected_library_wire.MAX_BYTES", 512):
            result = self.execute_with_delta("alice", "restore_selected", args)
        self.assertNotIn("delta", result)
        self.assertEqual(result["affected"], 1)
        self.assertFalse(self.request("alice", "get", identity=board["id"])["trashed"])

    def test_saved_board_delete_response_limit_logs_omission_and_keeps_receipt(self):
        boards = [self.create(name=f"Limit test {index}") for index in range(4)]
        args = dict(identities=[board["id"] for board in boards], generation=self.generation())
        with (
            patch("custom_components.vestahome.connected_library_wire.MAX_BYTES", 512),
            self.assertLogs(
                "custom_components.vestahome.connected_library_delta", level="DEBUG"
            ) as logs,
        ):
            result = self.execute_with_delta("alice", "delete_selected", args)
        self.assertEqual(
            logs.output,
            [
                "DEBUG:custom_components.vestahome.connected_library_delta:"
                "Library Saved board batch delete delta unavailable: reason=response_limit"
            ],
        )
        self.assertEqual(result["affected"], 4)
        self.assertNotIn("delta", result)

    def test_board_restore_batch_projects_the_exact_authorized_selection(self):
        targets = []
        for name in ("Restore one", "Restore two"):
            board = self.create(name=name)
            deleted = self.execute("alice", "delete", self.item_arguments(board))
            targets.append(deleted["references"][0])
        args = {"identities": [row[0] for row in targets], "generation": self.generation()}
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("bob", "restore_selected", args)
        result = self.execute_with_delta("alice", "restore_selected", args)
        self.assertEqual(result["references"], [])
        self.assertEqual(result["affected"], 2)
        rows = result["delta"]["entries"]
        self.assertEqual([row["id"] for row in rows], args["identities"])
        self.assertEqual(
            [int(row["revision"]) for row in rows], [int(row[1]) + 1 for row in targets]
        )
        self.assertTrue(all(not row["trashed"] for row in rows))

    def test_board_purge_batch_projects_the_saved_removal_revisions(self):
        removed = []
        for name in ("Purge one", "Purge two"):
            board = self.create(name=name)
            deleted = self.execute("alice", "delete", self.item_arguments(board))
            removed.extend(deleted["references"])
        result = self.execute_with_delta(
            "alice",
            "purge_selected",
            {
                "identities": [identity for identity, _ in removed],
                "generation": self.generation(),
            },
        )
        self.assertEqual(result["references"], [])
        self.assertEqual(result["affected"], 2)
        self.assertEqual(result["delta"]["removed"], removed)

    def test_board_category_rename_and_remove_project_member_count(self):
        identity, revision = self.execute("admin", "add_category", {"name": "Delta folder"})[
            "references"
        ][0]
        renamed = self.execute_with_delta(
            "admin",
            "rename_category",
            dict(identity=identity, revision=revision, name="Renamed folder"),
        )["delta"]["category"]
        board = self.create()
        self.execute("alice", "move", dict(self.item_arguments(board), category_id=identity))
        result = self.execute_with_delta(
            "admin",
            "delete_category",
            dict(
                identity=identity,
                revision=renamed["revision"],
                generation=self.generation(),
                disposition="keep",
            ),
        )
        self.assertEqual(result["affected"], 1)
        self.assertEqual(result["delta"]["entries"], [])

    def test_single_board_edits_project_only_the_affected_record(self):
        board = self.create()
        identity = board["id"]
        revision = board["revision"]
        for command, fields in (
            ("rename", {"name": "Renamed"}),
            ("set_tags", {"tags": ["Sample"]}),
            ("set_privacy", {"private": True}),
            ("set_privacy", {"private": False}),
            ("delete", {}),
            ("restore", {}),
            ("delete", {}),
            ("purge", {}),
        ):
            with self.subTest(command=command):
                result = self.execute_with_delta(
                    "alice",
                    command,
                    dict(identity=identity, revision=revision, **fields),
                    confirmed=True,
                )
                entries = result["delta"]["entries"]
                if command == "purge":
                    self.assertEqual(entries, [])
                else:
                    self.assertEqual(len(entries), 1)
                    self.assertEqual(entries[0]["id"], identity)
                    revision = entries[0]["revision"]

    def test_deleter_is_separate_from_saver_and_archive_has_no_explicit_deleter(self):
        original = self.create()
        self.execute("controller", "delete", self.item_arguments(original), confirmed=True)
        deleted = self.request("controller", "get", identity=original["id"])
        self.assertEqual(deleted["deleted_by"]["name"], "VestaHome Assistant")
        self.assertEqual(deleted["last_saver"], original["last_saver"])
        self.execute("alice", "restore", self.item_arguments(deleted))
        restored = self.request("alice", "get", identity=original["id"])
        self.assertEqual(restored["ownership"], original["ownership"])
        self.execute("controller", "delete", self.item_arguments(restored), confirmed=True)
        deleted = self.request("alice", "get", identity=original["id"])
        self.execute("alice", "purge", self.item_arguments(deleted), confirmed=True)
        self.repository.validate_startup()

    def test_last_saver_changes_on_overwrite_and_stays_with_archived_content(self):
        original = self.create()
        self.assertEqual(original["last_saver"]["saved_utc"], original["captured_utc"])
        self.assertIsNone(original["last_saver"]["name"])
        result = self.execute(
            "controller",
            "overwrite",
            self.item_arguments(original) | {"message": self.message, "transfer_ownership": True},
            confirmed=True,
        )
        current, archived = (
            self.request("controller", "get", identity=reference[0])
            for reference in result["references"]
        )
        self.assertEqual(current["last_saver"]["name"], "VestaHome Assistant")
        self.assertEqual(archived["last_saver"], original["last_saver"])
        self.assertIsNone(current["ownership"]["owner_group"])
        self.assertEqual(archived["ownership"], original["ownership"])
        self.repository.validate_startup()
        refreshed = self.request("alice", "get", identity=original["id"])
        self.assertEqual(refreshed["last_saver"], current["last_saver"])

    def test_duplicate_category_execute_proves_rollback_without_committed_receipt(self):
        self.execute("controller", "add_category", {"name": "Synthetic category"})
        arguments = {"name": "SYNTHETIC CATEGORY"}
        prepared, generation = self.prepare("controller", "add_category", arguments)
        before = self.request("controller", "categories")
        with self.assertRaisesRegex(LibraryError, "duplicate_category"):
            self.request(
                "controller",
                "execute",
                command="add_category",
                arguments=arguments,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
            )
        self.assertEqual(self.request("controller", "categories"), before)
        self.assertEqual(self.generation(), generation)
        self.assertIsNone(self.request("controller", "reconcile", token=prepared["token"]))

    def test_fresh_store_admission_and_legacy_paths_fail_closed_without_migration(self):
        before = self.repository.database._path.read_bytes()
        with self.assertRaises(LibraryStorageError):
            CatalogRepository(self.repository.database._path, self.text).validate_startup()
        with self.assertRaisesRegex(LibraryError, "unsupported_connected_library"):
            _dispatch(self.repository, json.dumps(dict(op="categories")))
        with self.assertRaises(LibraryError):
            self.repository.get(CANDLE)
        installation = InstallationRepository(self.repository.database._path)
        installation.validate_startup()
        self.assertIs(type(installation.repository), ConnectedLibraryRepository)
        self.assertEqual(self.repository.database._path.read_bytes(), before)
        with self.assertRaises(LibraryStorageError):
            self.repository.create_fresh()

    def test_group_scoped_names_allow_peer_private_and_public_collisions(self):
        alice = self.create("alice", "Same name", private=True)
        bob = self.create("bob", "Same name")
        self.assertNotEqual(alice["id"], bob["id"])
        self.assertNotEqual(alice["ownership"]["owner_group"], bob["ownership"]["owner_group"])
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.create("alice", " same NAME ")
        found = self.request("alice", "find_name", name="same name")
        self.assertEqual(found["ids"], [alice["id"]])
        self.repository.validate_startup()
        reopened = ConnectedLibraryRepository(self.repository.database._path, self.text)
        reopened.validate_startup()
        self.repository = reopened
        self.assertEqual(self.request("bob", "get", identity=bob["id"])["name"], "Same name")

    def test_full_private_snapshot_is_allowed_but_server_mutations_are_still_enforced(self):
        alice = self.create(private=True)
        raw = self.request("bob", "get", identity=alice["id"])
        self.assertTrue(raw["ownership"]["private"])
        for actor in ("bob", "owner", "admin"):
            for command, extras in (
                ("rename", {"name": "Stolen"}),
                ("delete", {}),
                ("overwrite", {"message": self.message}),
                ("set_privacy", {"private": False}),
            ):
                before = self.repository.database._path.read_bytes()
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.prepare(actor, command, self.item_arguments(alice) | extras)
                self.assertEqual(self.repository.database._path.read_bytes(), before)
        page = self.request("bob", "items")
        visible_raw = next(entry for entry in page["entries"] if entry["id"] == alice["id"])
        self.assertTrue(visible_raw["ownership"]["private"])

    def test_owner_overwrite_transfers_current_but_keeps_archive_ownership(self):
        alice = self.create()
        args = self.item_arguments(alice) | {"message": self.message, "transfer_ownership": True}
        prepared, generation = self.prepare("owner", "overwrite", args)
        self.assertTrue(prepared["confirmation_required"])
        with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
            self.request(
                "owner",
                "execute",
                command="overwrite",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
            )
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            self.request(
                "owner",
                "execute",
                command="rename",
                arguments=self.item_arguments(alice) | {"name": "Other"},
                generation=generation,
                token=prepared["token"],
                confirmed=True,
            )
        result = self.request(
            "owner",
            "execute",
            command="overwrite",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=True,
        )
        current = self.request("owner", "get", identity=alice["id"])
        archived = self.request("owner", "get", identity=result["references"][1][0])
        self.assertEqual(
            current["ownership"]["owner_group"],
            self.authority.capture(self.actors["owner"]).principal.group,
        )
        self.assertEqual(current["ownership"]["creator_computer"], "owner")
        self.assertNotEqual(current["ownership"]["lineage"], alice["ownership"]["lineage"])
        self.assertEqual(archived["ownership"], alice["ownership"])
        self.assertTrue(archived["trashed"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("owner", "restore", self.item_arguments(archived))
        self.repository.validate_startup()

    def test_admin_metadata_edits_use_target_group_namespace_not_admin_namespace(self):
        alice = self.create("alice", "First")
        self.create("admin", "Admin name")
        self.execute("admin", "rename", self.item_arguments(alice) | {"name": "Admin name"})
        changed = self.request("alice", "get", identity=alice["id"])
        self.assertEqual(changed["name"], "Admin name")
        self.assertEqual(changed["ownership"], alice["ownership"])
        self.create("alice", "Reserved")
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.execute("admin", "rename", self.item_arguments(changed) | {"name": "Reserved"})

    def test_privacy_tightening_is_sticky_for_archives_and_release_is_creator_only(self):
        item = self.create()
        result = self.execute(
            "alice", "overwrite", self.item_arguments(item) | {"message": self.message}
        )
        archive_id = result["references"][1][0]
        current = self.request("alice", "get", identity=item["id"])
        self.execute("alice", "set_privacy", self.item_arguments(current) | {"private": True})
        archived = self.request("alice", "get", identity=archive_id)
        self.assertTrue(archived["ownership"]["private"])
        current = self.request("alice", "get", identity=item["id"])
        self.execute("alice", "set_privacy", self.item_arguments(current) | {"private": False})
        self.assertTrue(self.request("alice", "get", identity=archive_id)["ownership"]["private"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("admin", "set_privacy", self.item_arguments(archived) | {"private": False})
        self.execute("alice", "set_privacy", self.item_arguments(archived) | {"private": False})
        self.assertFalse(self.request("alice", "get", identity=archive_id)["ownership"]["private"])
        self.repository.validate_startup()

    def test_private_copy_inherits_privacy_and_fresh_creation_defaults_public(self):
        item = self.create(private=True)
        result = self.execute(
            "alice",
            "copy",
            self.item_arguments(item) | {"name": "Copy", "category_id": SAVED_CATEGORY_ID},
        )
        copied = self.request("alice", "get", identity=result["references"][0][0])
        self.assertTrue(copied["ownership"]["private"])
        self.assertNotEqual(copied["ownership"]["lineage"], item["ownership"]["lineage"])
        self.assertFalse(self.create(name="Fresh")["ownership"]["private"])

    def test_bulk_and_category_protection_are_atomic_including_color_field(self):
        own = self.create()
        peer = self.create("bob", "Peer")
        before = self.repository.database._path.read_bytes()
        for ids in ([own["id"], peer["id"]], [own["id"], COLOR_FIELD]):
            with self.assertRaises(LibraryError):
                self.prepare(
                    "alice", "delete_selected", dict(identities=ids, generation=self.generation())
                )
            self.assertEqual(self.repository.database._path.read_bytes(), before)
        original = self.request("admin", "get", identity=COLOR_FIELD)
        with self.assertRaises(LibraryError):
            self.prepare(
                "controller",
                "move_original",
                dict(
                    identity=COLOR_FIELD,
                    revision=original["revision"],
                    generation=self.generation(),
                    category_id=SAVED_CATEGORY_ID,
                ),
            )
        categories = self.request("admin", "categories")
        category = next(
            row for row in categories["entries"] if row["id"] == original["category_id"]
        )
        with self.assertRaisesRegex(LibraryError, "protected_name"):
            self.prepare(
                "controller",
                "delete_category",
                dict(
                    identity=category["id"],
                    revision=category["revision"],
                    generation=self.generation(),
                    disposition="keep",
                ),
            )
        self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_revoke_or_changed_role_blocks_prepared_execution_and_foreign_original_lookup(self):
        item = self.create()
        args = self.item_arguments(item) | {"name": "Renamed"}
        prepared, generation = self.prepare("alice", "rename", args)
        value = self.roles.read()
        group = value["computers"]["alice"]["group"]
        self.roles.set_role(value["revision"], group, "Owner", before_commit=live)
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            self.request(
                "alice",
                "execute",
                command="rename",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
            )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("bob", "reconcile", token=prepared["token"])
        value = self.roles.read()
        self.roles.set_approval(value["revision"], "alice", False, before_commit=live)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("alice", "get", identity=item["id"])

    def test_lost_reply_reconciles_original_metadata_without_duplicate_archive(self):
        item = self.create()
        args = self.item_arguments(item) | {"message": self.message}
        prepared, generation = self.prepare("alice", "overwrite", args)
        with patch.object(
            self.repository, "_after_commit", side_effect=OSError("synthetic reply loss")
        ):
            with self.assertRaises(LibraryStorageError):
                self.request(
                    "alice",
                    "execute",
                    command="overwrite",
                    arguments=args,
                    generation=generation,
                    token=prepared["token"],
                    confirmed=False,
                )
        self.repository = ConnectedLibraryRepository(self.repository.database._path, self.text)
        self.repository.validate_startup()
        result = self.request("alice", "reconcile", token=prepared["token"])
        again = self.request(
            "alice",
            "execute",
            command="overwrite",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        self.assertEqual(result, again)
        self.assertEqual(len(result["references"]), 2)

    def test_forged_identity_fields_and_old_versions_never_reach_store(self):
        before = self.repository.database._path.read_bytes()
        for document in (
            dict(version=1, op="policy"),
            dict(version=2, op="policy", role="Admin"),
            dict(version=2, op="policy", owner_group="forged"),
        ):
            with self.assertRaises(LibraryError):
                dispatch(
                    self.repository,
                    self.authority,
                    self.actors["alice"],
                    json.dumps(document),
                    Fence(),
                )
        self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_same_group_clients_share_ownership_and_collision_namespace(self):
        value = self.roles.read()
        group = value["computers"]["alice"]["group"]
        self.roles.change(
            value["revision"], lambda state: state["computers"]["bob"].update(group=group), live
        )
        item = self.create("alice", "Linked private", private=True)
        self.execute("bob", "rename", self.item_arguments(item) | {"name": "Shared own"})
        changed = self.request("alice", "get", identity=item["id"])
        self.assertEqual(changed["ownership"]["creator_computer"], "alice")
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.create("bob", "Shared own")
        arguments = dict(name="SHARED OWN", category_id=SAVED_CATEGORY_ID, message=self.message)
        prepared, generation = self.prepare("bob", "create", arguments)
        token = prepared["token"]
        self.assertEqual(
            self.request(
                "bob",
                "execute",
                command="create",
                arguments=arguments,
                generation=generation,
                token=token,
                confirmed=False,
                rejections=1,
            ),
            {"rejection": "duplicate_name", "token": token},
        )
        self.assertIsNone(self.request("bob", "reconcile", token=token))

    def test_failed_precommit_rolls_back_payload_ownership_and_original_outcome(self):
        args = dict(
            name="Rollback", category_id=SAVED_CATEGORY_ID, message=self.message, private=True
        )
        prepared, generation = self.prepare("alice", "create", args)
        before = self.repository.database._path.read_bytes()
        with patch.object(
            self.repository, "_before_commit", side_effect=OSError("synthetic commit failure")
        ):
            with self.assertRaises(LibraryStorageError):
                self.request(
                    "alice",
                    "execute",
                    command="create",
                    arguments=args,
                    generation=generation,
                    token=prepared["token"],
                    confirmed=False,
                )
        self.assertEqual(self.repository.database._path.read_bytes(), before)
        self.assertIsNone(self.request("alice", "reconcile", token=prepared["token"]))
        self.repository.validate_startup()

    def test_corrupt_ownership_is_rejected_read_only_and_backup_retains_metadata(self):
        item = self.create(private=True)
        backup = self.directory / "backup.sqlite3"
        self.repository.backup(backup)
        restored = ConnectedLibraryRepository(backup, self.text)
        restored.validate_startup()
        self.repository = restored
        self.assertEqual(
            self.request("alice", "get", identity=item["id"])["ownership"], item["ownership"]
        )
        with closing(sqlite3.connect(backup)) as connection:
            connection.execute(
                "UPDATE item_ownership SET creator_computer='display name' WHERE id=?",
                (item["id"],),
            )
            connection.commit()
        before = backup.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
            restored.validate_startup()
        self.assertEqual(backup.read_bytes(), before)

    def test_removed_category_restore_does_not_grant_user_global_category_management(self):
        category = self.execute("alice", "add_category", {"name": "Temporary"})["references"][0]
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare(
                "alice",
                "rename_category",
                dict(identity=category[0], revision=category[1], name="Not permitted"),
            )
        item = self.create()
        self.execute("alice", "move", self.item_arguments(item) | {"category_id": category[0]})
        item = self.request("alice", "get", identity=item["id"])
        self.execute("alice", "delete", self.item_arguments(item))
        self.execute(
            "admin",
            "delete_category",
            dict(
                identity=category[0],
                revision=category[1],
                generation=self.generation(),
                disposition="empty",
            ),
        )
        archived = self.request("alice", "get", identity=item["id"])
        self.execute("alice", "restore", self.item_arguments(archived))
        restored = self.request("alice", "get", identity=item["id"])
        self.assertEqual(restored["category_id"], SAVED_CATEGORY_ID)
        categories = self.request("alice", "categories")
        self.assertNotIn(category[0], [entry["id"] for entry in categories["entries"]])

    def test_bundle_replacement_restore_and_private_overlay_prohibition(self):
        for actor in ("alice", "owner"):
            if actor == "alice":
                with self.assertRaises(LibraryError):
                    self.request(actor, "review_original", identity=CANDLE)
                continue
            review = self.request(actor, "review_original", identity=CANDLE)
            result = self.execute(
                actor,
                "replace_original",
                {"review": review, "message": self.message},
                confirmed=True,
            )
            replacement = self.request(actor, "get", identity=result["references"][0][0])
            self.assertIsNone(replacement["ownership"]["owner_group"])
            with self.assertRaises(LibraryError):
                self.prepare(
                    "admin", "set_privacy", self.item_arguments(replacement) | {"private": True}
                )
            original = self.request(actor, "get", identity=CANDLE)
            self.execute(
                actor,
                "restore_original",
                dict(identity=CANDLE, revision=original["revision"], generation=self.generation()),
            )
            self.repository.validate_startup()

    def test_independent_copy_of_protected_original_does_not_modify_catalog(self):
        original = self.request("alice", "get", identity=COLOR_FIELD)
        result = self.execute(
            "alice",
            "copy",
            dict(
                identity=COLOR_FIELD,
                revision=original["revision"],
                name="My color copy",
                category_id=SAVED_CATEGORY_ID,
                private=True,
            ),
        )
        copied = self.request("alice", "get", identity=result["references"][0][0])
        self.assertTrue(copied["ownership"]["private"])
        self.assertIsNone(copied["catalog_asset_id"])
        self.assertEqual(self.request("alice", "get", identity=COLOR_FIELD), original)

    def test_retained_collision_fixture_is_editable_by_id_without_admitting_new_duplicate(self):
        alice = self.create("alice", "Retained title")
        bob = self.create("bob", "Retained title")
        group = alice["ownership"]["owner_group"]
        # Fixture for the post-migration state; production linking remains the
        # next slice. Distinct IDs, creators and message lineages are preserved.
        with closing(sqlite3.connect(self.repository.database._path)) as connection:
            connection.execute(
                "UPDATE item_ownership SET owner_group=? WHERE id=?", (group, bob["id"])
            )
            connection.commit()
        value = self.roles.read()
        self.roles.change(
            value["revision"], lambda state: state["computers"]["bob"].update(group=group), live
        )
        found = self.request("alice", "find_name", name="Retained title")
        self.assertEqual(set(found["ids"]), {alice["id"], bob["id"]})
        self.execute("bob", "rename", self.item_arguments(bob) | {"name": "Retained title"})
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.create("alice", "Retained title")
        self.repository.validate_startup()

    def test_wrong_collection_never_mutates_same_generation_or_shared_catalog_id(self):
        from uuid import uuid4

        original = self.request("admin", "get", identity=CANDLE)
        before = self.repository.database._path.read_bytes()
        with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
            self.request(
                "admin",
                "prepare",
                command="hide_original",
                generation=self.generation(),
                collection=str(uuid4()),
                arguments=dict(
                    identity=CANDLE, revision=original["revision"], generation=self.generation()
                ),
            )
        self.assertEqual(self.repository.database._path.read_bytes(), before)
