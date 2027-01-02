"""Real role-bound schema-17 transactions using disposable synthetic stores."""

import base64
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_library_projection import (
    item_visibility,
    joined_item_visibility,
    rotation_visibility,
)
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.connected_library_wire import HistoryRequest, dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.connected_access import COLOR_FIELD, Resource
from custom_components.vestahome.domain.connected_ownership import Ownership
from custom_components.vestahome.domain.hashtags import HashtagSet
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_mutations import LibraryMutations
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.saved_rotation import ROOT_ID as ROTATION_ROOT
from custom_components.vestahome.library_catalog_records import CatalogRecords
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_records import ITEM_DETAIL_COLUMNS, LibraryRecords
from custom_components.vestahome.library_tag_records import write as write_tags
from tests import role_fixture
from tests.catalog_fixture import catalog_installation

ROOT = Path(__file__).resolve().parents[1]
CANDLE = "b34fa6e0-4d76-4fcb-9f82-51dad74b0002"


def live():
    """Synthetic live-management fence, never HA or a device."""


class Fence:
    def claim(self):
        live()


class ConnectedLibraryFixture:
    async def check_publication_readback(self, actor, receipt, *, rotation=False):
        """A retained result and its explicit original belong to the same live Library."""
        repository = self.library.connected_library.repository
        other = await self.worker(
            lambda: self.create_repository(self.directory / "replacement.sqlite3", self.text)
        )
        prefix = "rotation_publish" if rotation else "publish"
        mismatch = "connected_library_changed" if rotation else "connected_policy_changed"
        original = dict(collection=receipt["collection"], operation=receipt["operation"])
        execute = dict(original, permit=receipt["permit"], confirmed=True)
        if not rotation:
            original["permit"] = receipt["permit"]
        with patch.object(repository, "database", other.database):
            for action, values in (("execute", execute), ("original", original)):
                with self.subTest(action=action), self.assertRaisesRegex(LibraryError, mismatch):
                    await self.send(actor, f"{prefix}_{action}", **values)
        self.assertEqual(await self.send(actor, f"{prefix}_execute", **execute), receipt)
        recovered = await self.send(actor, f"{prefix}_original", **original)
        self.assertEqual(recovered["operation"], receipt["operation"])
        if not rotation:
            self.assertEqual(recovered, receipt)

    def forbid_collection_policy(self):
        """Internal consumers must not materialize full policy just to check binding."""
        query = ConnectedLibraryRepository.query

        def bounded(repository, access, request):
            if request["op"] == "policy":
                raise AssertionError("unexpected full policy projection")
            return query(repository, access, request)

        self.enterContext(patch.object(ConnectedLibraryRepository, "query", bounded))

    @staticmethod
    def catalog_text():
        return (ROOT / "contracts/spec/graphic-catalog-v1.json").read_text(encoding="utf-8")

    @staticmethod
    def open_installation(path):
        return catalog_installation(path)

    def create_repository(self, path, text):
        repository = ConnectedLibraryRepository(path, text)
        repository.create_fresh()
        return repository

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
        self.text = self.catalog_text()
        self.repository = self.create_repository(self.directory / "library.sqlite3", self.text)
        self.repository.validate_startup()
        self.roles = ConnectedRoleStore(self.directory / "roles.sqlite3")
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

    def create_product_board(self, actor, name, product, *, private=False):
        fields = {"product": "Note"} if product == "Note" else {}
        frame = NoteMessage.blank().to_data() if product == "Note" else self.message
        request = dict(
            command="create",
            generation=self.generation(),
            arguments=dict(
                name=name, category_id=SAVED_CATEGORY_ID, message=frame, private=private
            ),
            **fields,
        )
        prepared = self.request(actor, "prepare", **request)
        result = self.request(actor, "execute", **request, token=prepared["token"], confirmed=False)
        return self.request(actor, "get", identity=result["references"][0][0], **fields)


class ConnectedLibraryTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_public_create_has_one_identity_across_review_commit_and_restart(self):
        for product, frame in (("Flagship", self.message), ("Note", NoteMessage.blank().to_data())):
            scope = {"product": product} if product == "Note" else {}
            for explicit in (True, False):
                with self.subTest(product=product, explicit_at_review=explicit):
                    args = dict(
                        name=f"Public {product} {explicit}",
                        category_id=SAVED_CATEGORY_ID,
                        message=frame,
                    )
                    common = dict(command="create", generation=self.generation(), **scope)
                    public = args | {"private": False}
                    prepared = self.request(
                        "alice", "prepare", arguments=public if explicit else args, **common
                    )
                    token = prepared["token"]
                    execute = dict(token=token, confirmed=False, **common)
                    result = self.request(
                        "alice", "execute", arguments=args if explicit else public, **execute
                    )
                    self.repository = ConnectedLibraryRepository(
                        self.repository.database._path, self.text
                    )
                    self.repository.validate_startup()
                    original = self.request("alice", "reconcile", token=token, **scope)
                    self.assertEqual(original, result)
                    generation = self.generation()
                    with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                        self.request(
                            "alice", "execute", arguments=args | {"private": True}, **execute
                        )
                    self.assertEqual(self.generation(), generation)
                    peer = self.request("bob", "get", identity=result["references"][0][0], **scope)
                    self.assertEqual(peer["message"], frame)

    def test_transfer_matches_the_destination_product_and_alias_namespace(self):
        def link_owner_group(state):
            computers = state["computers"]
            source, destination = computers["bob"]["group"], computers["owner"]["group"]
            state["groups"][source] = state["groups"][destination]
            state["aliases"][source] = destination

        for product, other in (("Note", "Flagship"), ("Flagship", "Note")):
            with self.subTest(product=product):
                fields = {"product": "Note"} if product == "Note" else {}
                name = product + " ownership review"
                item = self.create_product_board("alice", name, product)
                self.create_product_board("owner", name, other)
                request = dict(
                    command="overwrite",
                    arguments=self.item_arguments(item)
                    | {"message": item["message"], "transfer_ownership": True},
                    **fields,
                )
                prepared = self.request("owner", "prepare", generation=self.generation(), **request)
                result = self.request(
                    "owner",
                    "execute",
                    generation=self.generation(),
                    token=prepared["token"],
                    confirmed=True,
                    **request,
                )
                self.repository = ConnectedLibraryRepository(
                    self.repository.database._path, self.text
                )
                self.repository.validate_startup()
                self.assertEqual(
                    self.request("owner", "reconcile", token=prepared["token"], **fields), result
                )
                name += " with alias"
                item = self.create_product_board("alice", name, product)
                self.create_product_board("bob", name.upper(), product)
                if product == "Note":
                    self.roles.change(self.roles.read()["revision"], link_owner_group, live)
                request["arguments"] = self.item_arguments(item) | {
                    "message": item["message"],
                    "transfer_ownership": True,
                }
                before = self.repository.database._path.read_bytes()
                with self.assertRaisesRegex(LibraryError, "duplicate_name"):
                    self.request("owner", "prepare", generation=self.generation(), **request)
                self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_stale_reviewed_bulk_policy_revision_is_rejected_for_both_products(self):
        for product in ("Note", "Flagship"):
            with self.subTest(product=product):
                for owner in ("alice", "admin"):
                    with self.subTest(owner=owner):
                        value = self.roles.read()
                        group = value["computers"]["alice"]["group"]
                        role_fixture.set_role(
                            self.roles, value["revision"], group, "Admin", before_commit=live
                        )
                        fields = {"product": "Note"} if product == "Note" else {}
                        item = self.create_product_board(owner, f"{product} stale {owner}", product)
                        policy = self.request("alice", "policy")
                        request = dict(
                            command="delete_selected",
                            generation=policy["generation"],
                            collection=policy["collection"],
                            arguments=dict(
                                generation=policy["generation"],
                                identities=[item["id"]],
                                revisions=[item["revision"]],
                            ),
                            **fields,
                        )
                        prepared = self.request(
                            "alice", "prepare", **request, policy_revision=policy["policy_revision"]
                        )
                        value = self.roles.read()
                        role_fixture.set_role(
                            self.roles, value["revision"], group, "User", before_commit=live
                        )
                        before = self.repository.database._path.read_bytes()
                        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
                            self.request(
                                "alice",
                                "prepare",
                                **request,
                                policy_revision=policy["policy_revision"],
                            )
                        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
                            self.request(
                                "alice",
                                "execute",
                                **request,
                                token=prepared["token"],
                                confirmed=False,
                            )
                        self.assertEqual(self.repository.database._path.read_bytes(), before)
                        self.assertEqual(self.generation(), policy["generation"])
                        self.assertIsNone(
                            self.request("alice", "reconcile", token=prepared["token"], **fields)
                        )

    def test_board_and_rotation_sql_scope_matches_the_connected_view_rule(self):
        actors = {name: self.authority.capture(actor) for name, actor in self.actors.items()}
        alice = actors["alice"].principal.group
        previous_group = str(uuid4())
        rows = [
            (owner, private, deleted)
            for owner in (None, alice, previous_group, actors["bob"].principal.group)
            for private in (False, True)
            for deleted in (False, True)
            if owner or not private
        ]
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.executescript(
                "CREATE TABLE items(id INTEGER PRIMARY KEY,trashed INTEGER NOT NULL);"
                "CREATE TABLE item_ownership(id INTEGER PRIMARY KEY,owner_group TEXT,private INTEGER NOT NULL);"
                "CREATE VIEW rotations AS SELECT i.id,o.owner_group,o.private,i.trashed AS deleted"
                " FROM items i JOIN item_ownership o USING(id);"
            )
            connection.executemany(
                "INSERT INTO items VALUES (?,?)",
                ((key, deleted) for key, (_, _, deleted) in enumerate(rows)),
            )
            connection.executemany(
                "INSERT INTO item_ownership VALUES (?,?,?)",
                ((key, owner, private) for key, (owner, private, _) in enumerate(rows)),
            )
            for role, captured in actors.items():
                access = replace(captured, aliases=((previous_group, alice),))
                expected = [
                    (key,)
                    for key, (owner, private, deleted) in enumerate(rows)
                    if access.decision(
                        "View", Resource("LibraryItem", access.owner(owner), private, deleted)
                    )
                    == "Allowed"
                ]
                for source, (condition, parameters) in (
                    ("items", item_visibility(access)),
                    (
                        "items i JOIN item_ownership o USING(id)",
                        joined_item_visibility(access, items="i"),
                    ),
                    ("rotations r", rotation_visibility(access)),
                ):
                    with self.subTest(role=role, source=source):
                        result = connection.execute(
                            "SELECT id FROM " + source + " WHERE " + condition + " ORDER BY id",
                            parameters,
                        ).fetchall()
                        self.assertEqual(result, expected)

    def test_board_page_permissions_read_links_in_one_query_without_frames(self):
        review = self.request("owner", "review_original", identity=CANDLE)
        replacement = self.execute(
            "owner",
            "replace_original",
            {"review": review, "message": self.message},
            confirmed=True,
        )["references"][0][0]
        private = self.create(name="Private Flagship", private=True)["id"]
        policy = self.request("alice", "policy")
        command = dict(
            collection=policy["collection"],
            generation=policy["generation"],
            command="create",
            product="Note",
            arguments=dict(
                name="Private Note",
                category_id=SAVED_CATEGORY_ID,
                message=NoteMessage.blank().to_data(),
                private=True,
            ),
        )
        token = self.request("alice", "prepare", **command)["token"]
        note = self.request("alice", "execute", **command, token=token, confirmed=False)[
            "references"
        ][0][0]

        for product, key, options in (
            ("Flagship", private, {"presentation": True, "users_only": True}),
            ("Note", note, {"product": "Note", "include_details": True}),
        ):
            with self.subTest(product=product):
                if product == "Note":
                    with patch.object(Ownership, "as_data", side_effect=AssertionError("Owner")):
                        rows = self._permission_page("alice", options)
                    self.assertTrue(rows[key]["private"])
                    self.assertNotIn("ownership", rows[key])
                else:
                    rows = self._permission_page("alice", options)
                    self.assertTrue(rows[key]["ownership"]["private"])
                    self.assertNotIn("private", rows[key])
                self.assertTrue(rows[key]["can_delete"])
                self.assertTrue(rows[key]["can_rename"])
                self.assertTrue(rows[key]["can_recategorize"])
                self.assertFalse(rows[key]["can_restore"])
                self.assertNotIn(key, self._permission_page("bob", options))
                exact = {"product": "Note"} if product == "Note" else {"presentation": True}
                self._check_exact_board_read(key, rows[key]["revision"], exact)
                if product == "Flagship":
                    self.assertFalse(rows[replacement]["can_delete"])

        controller = self._permission_page("controller", {"presentation": True})[replacement]
        self.assertFalse(controller["can_privacy"])
        self.assertFalse(controller["can_set_tags"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare(
                "controller", "set_tags", self.item_arguments(controller) | {"tags": ["Tag"]}
            )

    def _check_exact_board_read(self, identity, revision, options):
        current = self.request(
            "alice", "get", identity=identity, expected_revision=revision, **options
        )
        self.assertEqual(current["revision"], revision)
        self.assertIn("message", current)
        wrong = str(int(revision) + 1)
        with patch.object(LibraryRecords, "item", side_effect=AssertionError("Payload read")):
            with self.assertRaisesRegex(LibraryError, "stale_revision"):
                self.request("alice", "get", identity=identity, expected_revision=wrong, **options)
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.request("bob", "get", identity=identity, expected_revision=wrong, **options)

    def _permission_page(self, actor, options):
        queries = []
        read_links = CatalogRecords.page_links

        def trace_links(catalog, identities):
            catalog.connection.set_trace_callback(queries.append)
            try:
                return read_links(catalog, identities)
            finally:
                catalog.connection.set_trace_callback(None)

        with (
            patch.object(CatalogRecords, "page_links", trace_links),
            patch.object(LibraryRecords, "item", side_effect=AssertionError("Payload read")),
        ):
            rows = self.request(actor, "items", include_permissions=True, **options)["entries"]
        self.assertEqual(
            sum("FROM catalog_overlays WHERE replacement_id IN" in sql for sql in queries),
            bool(rows),
        )
        self.assertTrue(all("message" not in row for row in rows))
        return {row["id"]: row for row in rows}

    def test_private_board_permissions_and_original_recovery_match_across_products(self):

        def wire(product):
            return {"product": "Note"} if product == "Note" else {}

        def prepare(product, command, arguments):
            policy = self.request("alice", "policy")
            fields = dict(
                generation=policy["generation"],
                collection=policy["collection"],
                command=command,
                arguments=arguments,
                **wire(product),
            )
            approval = self.request("alice", "prepare", **fields)
            return fields | dict(
                token=approval["token"], confirmed=approval["confirmation_required"]
            )

        def read_result(actor, product, identity):
            try:
                options = wire(product) if product == "Note" else {"presentation": True}
                return "message" in self.request(actor, "get", identity=identity, **options)
            except LibraryError as error:
                return error.code

        held = {}
        access = {}
        for product, frame in (("Flagship", self.message), ("Note", NoteMessage.blank().to_data())):
            with self.subTest(product=product):
                request = prepare(
                    product,
                    "create",
                    dict(
                        name=f"Private {product}",
                        category_id=SAVED_CATEGORY_ID,
                        message=frame,
                        private=True,
                    ),
                )
                generation_before = int(self.generation())
                self.request("alice", "execute", **request)  # Discard the accepted reply.
                original = self.request(
                    "alice", "reconcile", token=request["token"], **wire(product)
                )
                identity, revision = original["references"][0]
                self.assertEqual(int(self.generation()), generation_before + 1)
                self.assertEqual(
                    self.request("alice", "reconcile", token=request["token"], **wire(product)),
                    original,
                )
                self.assertEqual(int(self.generation()), generation_before + 1)
                for actor in ("bob", "owner", "admin"):
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        self.request(actor, "reconcile", token=request["token"], **wire(product))
                for command in ("delete_selected", "restore_selected"):
                    with patch.object(
                        LibraryRecords, "item", side_effect=AssertionError("Board frame opened")
                    ):
                        lifecycle = prepare(
                            product,
                            command,
                            dict(
                                identities=[identity],
                                generation=self.generation(),
                                revisions=[revision],
                            ),
                        )
                    result = self.request("alice", "execute", **lifecycle, delta=1)
                    (entry,) = result["delta"]["entries"]
                    self.assertEqual(entry["id"], identity)
                    self.assertNotIn("message", entry)
                    revision = entry["revision"]
                    self.assertEqual(
                        self.request(
                            "alice", "reconcile", token=lifecycle["token"], **wire(product)
                        ),
                        {key: value for key, value in result.items() if key != "delta"},
                    )
                access[product] = [
                    read_result(actor, product, identity)
                    for actor in ("alice", "bob", "owner", "admin", "controller")
                ]
                self.assertTrue(access[product][0] is True and access[product][-1] is True)
                self.assertNotIn(True, access[product][1:-1])
                with self.assertRaisesRegex(LibraryError, "stale_revision"):
                    prepare(product, "rename", dict(identity=identity, revision="1", name="Stale"))
                held[product] = (
                    identity,
                    prepare(
                        product,
                        "rename",
                        dict(identity=identity, revision=revision, name="Retired"),
                    ),
                )

        self.assertEqual(access["Flagship"], access["Note"])
        roles = self.roles.read()
        group = roles["computers"]["alice"]["group"]
        role_fixture.set_role(self.roles, roles["revision"], group, "Owner", before_commit=live)
        unchanged = self.generation()
        for product, (identity, request) in held.items():
            with self.subTest(product=product):
                with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
                    self.request("alice", "execute", **request)
                item = self.request("alice", "get", identity=identity, **wire(product))
                self.assertEqual(item["name"], f"Private {product}")
                self.assertEqual(self.generation(), unchanged)

    def test_aliased_owner_has_same_board_access_on_page_detail_and_lifecycle(self):
        cases = []
        for product, frame in (("Flagship", self.message), ("Note", NoteMessage.blank().to_data())):
            scope = {"product": "Note"} if product == "Note" else {}
            arguments = dict(
                name=f"Private {product}",
                category_id=SAVED_CATEGORY_ID,
                message=frame,
                private=True,
            )
            command = dict(
                command="create", arguments=arguments, generation=self.generation(), **scope
            )
            prepared = self.request("alice", "prepare", **command)
            result = self.request(
                "alice", "execute", **command, token=prepared["token"], confirmed=False
            )
            cases.append((product, scope, *result["references"][0]))

        def link_groups(value):
            computers = value["computers"]
            value["aliases"][computers["alice"]["group"]] = computers["bob"]["group"]

        self.roles.change(self.roles.read()["revision"], link_groups, live)
        for product, scope, identity, revision in cases:
            with self.subTest(product=product):
                presentation = scope or {"presentation": True}
                for deleted, action in ((False, "delete"), (True, "restore")):
                    page = self.request(
                        "bob", "items", include_permissions=True, trashed=deleted, **presentation
                    )
                    (row,) = (entry for entry in page["entries"] if entry["id"] == identity)
                    self.assertTrue(row[f"can_{action}"])
                    self.assertEqual(row["revision"], revision)
                    self.assertEqual(
                        self.request(
                            "bob", "get", identity=identity, expected_revision=revision, **scope
                        )["revision"],
                        revision,
                    )
                    command = dict(
                        command=action,
                        generation=self.generation(),
                        arguments=dict(identity=identity, revision=revision),
                        **scope,
                    )
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        self.request("admin", "prepare", **command)
                    prepared = self.request("bob", "prepare", **command)
                    after = self.request(
                        "bob", "execute", **command, token=prepared["token"], confirmed=False
                    )
                    revision = after["references"][0][1]

    def test_visible_board_window_is_generation_bound_and_keeps_view_authority(self):
        board = self.create(private=True)
        self.execute("alice", "set_tags", self.item_arguments(board) | {"tags": ["VisibleTag"]})
        arguments = {"identities": [board["id"]], "generation": self.generation()}
        window = self.request("alice", "get_boards", presentation=True, **arguments)
        self.assertEqual([entry["id"] for entry in window["entries"]], [board["id"]])
        self.assertEqual(window["entries"][0]["tags"], ["VisibleTag"])
        packed = self.request(
            "alice", "get_boards", presentation=True, frame_format="palette-v1", **arguments
        )["entries"][0]["message"]
        plain = window["entries"][0]["message"]
        self.assertEqual(packed["format"], "palette-v1")
        self.assertEqual(
            [
                packed["palette"][index]
                for index in base64.b64decode(packed["cells"], validate=True)
            ],
            [value for row in plain["bits"] for value in row],
        )
        with self.assertRaisesRegex(LibraryError, "invalid_operation"):
            self.request("alice", "get_boards", frame_format="unknown", **arguments)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("bob", "get_boards", presentation=True, **arguments)
        self.create(name="Advances generation")
        self.assertEqual(
            self.request("alice", "get_boards", presentation=True, **arguments), {"status": "stale"}
        )
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            self.request("alice", "get_boards", **arguments)

    def test_board_metadata_batch_proves_view_and_move_without_frames(self):
        own = self.create(private=True)
        peer = self.create("bob", "Peer public metadata")
        request = dict(
            identities=[own["id"], peer["id"], CANDLE],
            generation=self.generation(),
            metadata_only=True,
        )
        with patch(
            "custom_components.vestahome.library_records.decode_board_frame",
            side_effect=AssertionError("Metadata could not decode a stored frame"),
        ):
            result = self.request("alice", "get_boards", **request)
            prepared, _generation = self.prepare(
                "alice",
                "move",
                self.item_arguments(own) | {"category_id": SAVED_CATEGORY_ID},
            )
            self.assertIn("token", prepared)
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.request("bob", "get_boards", **request)
        self.assertEqual([row["id"] for row in result["entries"]], request["identities"])
        self.assertEqual([row["can_move"] for row in result["entries"]], [True, False, False])
        self.assertTrue(all("message" not in row for row in result["entries"]))
        with self.assertRaisesRegex(LibraryError, "invalid_operation"):
            self.request("alice", "get_boards", frame_format="palette-v1", **request)

    def test_history_admission_is_the_same_for_both_products(self):
        collection = self.request("alice", "policy")["collection"]

        payload = json.dumps(dict(version=2, op="history_list", collection=collection))
        for actor in ("alice", "owner", "admin", "controller"):
            with self.subTest(actor=actor):
                request = dispatch(
                    self.repository, self.authority, self.actors[actor], payload, Fence()
                )
                self.assertIsInstance(request, HistoryRequest)
                self.assertNotIn("product", request.request)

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
        role_fixture.set_role(
            self.roles,
            roles["revision"],
            roles["computers"]["alice"]["group"],
            "Owner",
            before_commit=live,
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("controller", "board_category_counts", **binding)

    def test_flagship_compact_peer_moves_supply_authorized_counts_for_both_board_scopes(self):
        category = self.execute("alice", "add_category", {"name": "Peer Board destination"})[
            "references"
        ][0][0]
        rows = [self.create(name=f"Peer Board {index}", private=index == 72) for index in range(73)]
        base = self.generation()
        for row in rows:
            self.execute("alice", "move", self.item_arguments(row) | {"category_id": category})
        policy = self.request("bob", "policy")
        fields = dict(
            collection=policy["collection"],
            generation=policy["generation"],
            base_generation=base,
            policy_revision=policy["policy_revision"],
            compact_moves=True,
        )
        expected = [dict(id=row["id"], category_id=category, revision="2") for row in rows[:-1]]
        for users_only in (True, False):
            with self.subTest(users_only=users_only):
                delta = self.request("bob", "library_peer_delta", **fields, users_only=users_only)[
                    "delta"
                ]
                self.assertEqual(delta["moves"], dict(kind="boards", rows=expected))
                self.assertEqual(delta["entries"], [])
                self.assertNotIn(rows[-1]["id"], str(delta))
                categories = self.request(
                    "bob", "categories", limit=64, presentation=True, users_only=users_only
                )
                self.assertEqual(delta["active_counts"]["active"], categories["counts"]["active"])
                self.assertEqual(
                    delta["active_counts"]["entries"],
                    {row["id"]: row["active_count"] for row in categories["entries"]},
                )
        self.assertIsNone(
            self.request(
                "bob", "library_peer_delta", **(fields | {"policy_revision": "0"}), users_only=True
            )["delta"]
        )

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
        role_fixture.set_role(self.roles, value["revision"], group, "Owner", before_commit=live)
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

    def test_peer_content_receipts_have_one_projection_and_privacy_rule(self):
        for scope, frame in (
            ({}, self.message),
            ({"product": "Note"}, NoteMessage.blank().to_data()),
        ):
            with self.subTest(product=scope.get("product", "Flagship")):
                policy = self.request("bob", "policy")

                def change(command, scope=scope, **arguments):
                    fields = dict(
                        command=command,
                        arguments=arguments,
                        generation=self.generation(),
                        **scope,
                    )
                    prepared = self.request("alice", "prepare", **fields)
                    return self.request(
                        "alice", "execute", **fields, token=prepared["token"], confirmed=True
                    )["references"][0][0]

                fields = dict(category_id=SAVED_CATEGORY_ID, message=frame)
                source = change("create", name="Public", private=False, **fields)
                private = change("create", name="Hidden", private=True, **fields)
                change("set_tags", identity=source, revision="1", tags=["Visible"])
                copy = change(
                    "copy",
                    name="Copy",
                    category_id=SAVED_CATEGORY_ID,
                    identity=source,
                    revision="2",
                    private=False,
                )
                change("overwrite", identity=copy, revision="1", message=frame)
                request = dict(
                    collection=policy["collection"],
                    generation=self.generation(),
                    base_generation=policy["generation"],
                    policy_revision=policy["policy_revision"],
                    compact_moves=True,
                    **scope,
                )
                self._check_peer_content(request, source, private, copy, frame)

    def _check_peer_content(self, request, source, private, copy, frame):
        connect = self.repository.database._connect
        reads = {"ownership": 0, "frame": 0}

        def count(sql):
            if sql.startswith(
                "SELECT owner_group,creator_computer,private,lineage FROM item_ownership"
            ):
                reads["ownership"] += 1
            elif sql.startswith(f"SELECT {ITEM_DETAIL_COLUMNS},"):
                reads["frame"] += 1

        def traced(**options):
            connection = connect(**options)
            connection.set_trace_callback(count)
            return connection

        # Every request must start cold, even when the generation is unchanged.
        for attempt in (1, 2):
            with patch.object(self.repository.database, "_connect", traced):
                delta = self.request("bob", "library_peer_delta", **request)["delta"]
            self.assertNotIn(private, str(delta))
            self.assertNotIn("_last_saver", str(delta))
            rows = {row["id"]: row for row in delta["entries"]}
            self.assertEqual(set(rows), {source, copy})
            self.assertEqual(rows[source]["message"], frame)
            self.assertEqual(rows[source]["tags"], ["Visible"])
            self.assertEqual(rows[copy]["revision"], "2")
            self.assertTrue(all(not row["ownership"]["private"] for row in rows.values()))
            self.assertEqual(reads, {"ownership": 2 * attempt, "frame": 2 * attempt})

    def test_note_peer_moves_are_receipt_backed_and_product_and_visibility_scoped(self):
        category = self.execute("alice", "add_category", {"name": "Peer Note destination"})[
            "references"
        ][0][0]

        def note(actor, op, **fields):
            raw = json.dumps(dict(version=2, product="Note", op=op, **fields))
            return json.loads(
                dispatch(self.repository, self.authority, self.actors[actor], raw, Fence())
            )["result"]

        def change(command, arguments):
            policy = self.request("alice", "policy")
            fields = dict(
                command=command,
                arguments=arguments,
                generation=policy["generation"],
                collection=policy["collection"],
            )
            prepared = note("alice", "prepare", **fields)
            result = note("alice", "execute", **fields, token=prepared["token"], confirmed=True)
            return result, prepared["token"]

        identities = []
        for index in range(73):
            created, _ = change(
                "create",
                dict(
                    name=f"Peer Note {index:02}",
                    category_id=SAVED_CATEGORY_ID,
                    message=NoteMessage.blank().to_data(),
                    private=index == 72,
                ),
            )
            identities.append(created["references"][0][0])
        base = self.generation()
        for identity in identities:
            result, token = change(
                "move", dict(identity=identity, revision="1", category_id=category)
            )
            self.assertEqual(note("alice", "reconcile", token=token), result)
        policy = self.request("bob", "policy")
        fields = dict(
            collection=policy["collection"],
            generation=policy["generation"],
            base_generation=base,
            policy_revision=policy["policy_revision"],
            compact_moves=True,
        )
        self.assertIsNone(self.request("bob", "library_peer_delta", **fields)["delta"])
        delta = note("bob", "library_peer_delta", **fields)["delta"]
        self.assertEqual(delta["product"], "Note")
        self.assertEqual(
            delta["moves"]["rows"],
            [dict(id=identity, revision="2", category_id=category) for identity in identities[:-1]],
        )
        self.assertNotIn(identities[-1], str(delta))
        self.assertEqual(delta["active_counts"]["entries"][category], "72")
        self.assertEqual(delta["active_counts"]["active"], "72")
        self.assertIsNone(
            note("bob", "library_peer_delta", **(fields | {"policy_revision": "0"}))["delta"]
        )
        rename_base = policy["generation"]
        for identity, name in (
            (identities[0], "Renamed peer Note"),
            (identities[-1], "Private rename"),
        ):
            result, token = change("rename", dict(identity=identity, revision="2", name=name))
            self.assertEqual(note("alice", "reconcile", token=token), result)
        policy = self.request("bob", "policy")
        controller = self.request("controller", "policy")
        self.assertEqual(controller["move_floors"]["note_renames"], rename_base)
        updates = fields | {"base_generation": rename_base, "generation": policy["generation"]}
        delta = note("bob", "library_peer_delta", **updates)["delta"]
        self.assertEqual(
            delta["board_renames"],
            [
                dict(
                    id=identities[0],
                    revision="3",
                    category_id=category,
                    trashed=False,
                    name="Renamed peer Note",
                )
            ],
        )
        self.assertNotIn("Private rename", str(delta))
        self.assertNotIn("moves", delta)
        self.assertIsNone(
            note("bob", "library_peer_delta", **(updates | {"base_generation": base}))["delta"]
        )
        edit_base = self.generation()
        for identity, name in (
            (identities[0], "Edited Note in Saved"),
            (identities[-1], "Private edit"),
        ):
            change(
                "edit",
                dict(identity=identity, revision="3", name=name, category_id=SAVED_CATEGORY_ID),
            )
        edits = note(
            "bob",
            "library_peer_delta",
            **(updates | {"base_generation": edit_base, "generation": self.generation()}),
            board_metadata=True,
            users_only=True,
        )["delta"]
        self.assertEqual(edits["entries"], [])
        (edit,) = edits["board_edits"]
        self.assertEqual(
            (edit["id"], edit["revision"], edit["name"], edit["category_id"]),
            (identities[0], "4", "Edited Note in Saved", SAVED_CATEGORY_ID),
        )
        self.assertEqual(edits["active_counts"]["entries"][category], "71")
        self.assertEqual(edits["active_counts"]["entries"][SAVED_CATEGORY_ID], "1")
        self.assertNotIn(identities[-1], str(edits))
        self.assertNotIn("message", str(edits))
        with self.repository.peer_changes_lock:
            self.repository.peer_changes.clear()
        self.assertIsNone(note("bob", "library_peer_delta", **updates)["delta"])

    def test_note_rotation_save_and_original_use_the_shared_product_scope(self):

        def prepare(command, arguments):
            request = dict(
                product="Note", command=command, arguments=arguments, generation=self.generation()
            )
            token = self.request("alice", "prepare", **request)["token"]
            return request | {"token": token, "confirmed": True}

        frame = NoteMessage.blank().to_data()
        source = self.request(
            "alice",
            "execute",
            **prepare(
                "create", dict(name="Note source", category_id=SAVED_CATEGORY_ID, message=frame)
            ),
        )["references"][0][0]
        identity = str(uuid4())
        definition = dict(
            version=2,
            product="Note",
            frequency_minutes=5,
            duration_minutes=20,
            entries=[
                dict(id=str(uuid4()), board=source, message=frame, transition=None)
                for _ in range(2)
            ],
        )
        save = prepare(
            "rotation_save",
            dict(
                identity=identity,
                revision="0",
                name="Note Rotation",
                category_id=ROTATION_ROOT,
                definition=definition,
            ),
        )
        receipt = self.request("alice", "execute", **save)
        self.assertEqual(receipt["references"], [[identity, "1"]])
        self.repository = ConnectedLibraryRepository(self.repository.database._path, self.text)
        self.repository.validate_startup()
        self.assertEqual(
            self.request("alice", "reconcile", product="Note", token=save["token"]), receipt
        )
        with self.assertRaises(LibraryError):
            self.request("alice", "reconcile", token=save["token"])
        collection = self.request("alice", "policy")["collection"]
        item = self.request(
            "alice", "rotation_get", product="Note", collection=collection, identity=identity
        )
        self.assertEqual(item["definition"], definition)
        with self.assertRaises(LibraryError):
            self.request("alice", "rotation_get", collection=collection, identity=identity)
        options = dict(collection=collection, tags=[], match_all=False, limit=32, cursor=None)
        self.assertEqual(self.request("alice", "rotation_items", **options)["entries"], [])
        note_items = self.request("alice", "rotation_items", product="Note", **options)
        self.assertEqual([entry["id"] for entry in note_items["entries"]], [identity])
        folder = str(uuid4())
        self.execute(
            "alice",
            "rotation_add_category",
            dict(identity=folder, name="Shared rotation folder", parent=ROTATION_ROOT),
        )
        policy = self.request("alice", "policy")
        receipt = self.request(
            "alice",
            "execute",
            **prepare("rotation_move", dict(identity=identity, revision="1", category_id=folder)),
            delta=1,
        )
        self.assertTrue(receipt["delta"]["definition_unchanged"])
        self.assertEqual(receipt["delta"]["rotations"][0]["category_id"], folder)
        updated = self.request("controller", "policy")
        self.assertEqual(updated["move_floors"]["note_rotations"], policy["generation"])
        projection = dict(
            collection=collection,
            policy_revision=policy["policy_revision"],
            generation=receipt["generation"],
            base_generation=policy["generation"],
            compact_moves=True,
        )
        delta = self.request("alice", "library_peer_delta", product="Note", **projection)["delta"]
        self.assertEqual(
            delta["moves"],
            dict(
                kind="rotations",
                rows=[
                    dict(id=identity, revision="2", category_id=folder),
                ],
            ),
        )
        self.assertNotIn("active_counts", delta)
        self.assertIsNone(self.request("alice", "library_peer_delta", **projection)["delta"])
        moved = self.request(
            "alice", "rotation_get", product="Note", collection=collection, identity=identity
        )
        self.assertEqual((moved["category_id"], moved["revision"]), (folder, "2"))
        self.request(
            "alice", "execute", **prepare("rotation_delete", dict(identity=identity, revision="2"))
        )
        deleted = self.request("alice", "rotation_items", product="Note", trashed=True, **options)
        self.assertEqual([entry["id"] for entry in deleted["entries"]], [identity])
        self.request(
            "alice", "execute", **prepare("rotation_restore", dict(identity=identity, revision="3"))
        )
        restored = self.request(
            "alice", "rotation_get", product="Note", collection=collection, identity=identity
        )
        self.assertEqual((restored["revision"], restored["definition"]), ("4", definition))

    def test_mixed_note_paging_counts_and_stale_cursor_baseline(self):
        from time import perf_counter

        from tests.test_note_playground import frame_with

        for index in range(36):
            item = self.create("alice", f"Paging Flagship {index:02}")
            if index % 2:
                self.execute("alice", "delete", self.item_arguments(item))

        def note(op, **fields):
            payload = json.dumps(dict(version=2, product="Note", op=op, **fields))
            return json.loads(
                dispatch(self.repository, self.authority, self.actors["alice"], payload, Fence())
            )["result"]

        def change(command, arguments):
            policy = self.request("alice", "policy")
            request = dict(
                command=command,
                arguments=arguments,
                generation=policy["generation"],
                collection=policy["collection"],
            )
            token = note("prepare", **request)["token"]
            return note("execute", **request, token=token, confirmed=True)

        def page_with_one_ownership_batch(read):
            statements = []
            connect = self.repository.database._connect

            def trace_connection(**options):
                connection = connect(**options)
                connection.set_trace_callback(statements.append)
                return connection

            with patch.object(self.repository.database, "_connect", trace_connection):
                page = read()
            batch = [sql for sql in statements if sql.startswith("SELECT id,owner_group,")]
            self.assertEqual(len(batch), 1)
            self.assertTrue(all(row["id"] in batch[0] for row in page["entries"]))
            self.assertFalse(
                any(sql.startswith("SELECT owner_group,creator_computer,") for sql in statements)
            )
            return page

        expected = {False: set(), True: set()}
        for index in range(70):
            identity, revision = change(
                "create",
                dict(
                    name=f"Paging Note {index:02}",
                    category_id=SAVED_CATEGORY_ID,
                    message=frame_with("Heart").to_data(),
                ),
            )["references"][0]
            deleted = bool(index % 2)
            if deleted:
                change("delete", dict(identity=identity, revision=revision))
            expected[deleted].add(identity)

        started = perf_counter()
        categories = note("categories")
        elapsed_categories = 1000 * (perf_counter() - started)
        self.assertEqual(
            (categories["counts"]["active"], categories["counts"]["deleted"]), ("35", "35")
        )
        category = next(row for row in categories["entries"] if row["id"] == SAVED_CATEGORY_ID)
        self.assertEqual((category["active_count"], category["deleted_count"]), ("35", "35"))
        elapsed_pages = []
        for deleted in (False, True):
            options = dict(
                trashed=deleted, category_id=SAVED_CATEGORY_ID, limit=32, include_details=True
            )
            started = perf_counter()
            first = note("items", **options, include_categories=True)
            second = note("items", **options, cursor=first["next_cursor"])
            self.assertEqual(first["category_page"], categories)
            self.assertEqual(first["category_page"]["generation"], first["generation"])
            self.assertEqual(first["category_page"]["policy_revision"], first["policy_revision"])
            self.assertNotIn("category_page", second)
            with self.assertRaisesRegex(LibraryError, "invalid_page"):
                note("items", **options, cursor=first["next_cursor"], include_categories=True)
            permitted = page_with_one_ownership_batch(
                lambda options=options: note("items", **options, include_permissions=True)
            )
            self.assertEqual(permitted["policy_revision"], first["policy_revision"])
            for row in permitted["entries"]:
                self.assertFalse(row["is_original"])
                self.assertIs(row["can_delete"], not deleted)
                self.assertIs(row["can_restore"], deleted)
                self.assertIs(row["can_purge"], deleted)
            with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                self.request("alice", "items", **options, cursor=first["next_cursor"])
            with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                stripped = first["next_cursor"] | {"scope": first["next_cursor"]["scope"][:-1]}
                note("items", **options, cursor=stripped)
            elapsed_pages.append(1000 * (perf_counter() - started))
            self.assertEqual((len(first["entries"]), len(second["entries"])), (32, 3))
            self.assertIsNone(second["next_cursor"])
            self.assertEqual(
                first["next_cursor"]["scope"],
                ["catalog-user-items", SAVED_CATEGORY_ID, deleted, "Note"],
            )
            backwards = note("items", **options, backwards=True, cursor=second["previous_cursor"])
            self.assertEqual(backwards["entries"], first["entries"])
            recent = note("items", **options, recent=True)
            self.assertEqual(
                recent["next_cursor"]["scope"],
                ["catalog-user-items-recent", SAVED_CATEGORY_ID, deleted, "Note"],
            )
            with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
                note("items", **options, recent=True, cursor=first["next_cursor"])
            found = [row["id"] for page in (first, second) for row in page["entries"]]
            for page in (first, second):
                for row in page["entries"]:
                    self.assertEqual(row["category_name"], category["name"])
                    self.assertTrue(row["captured_utc"].endswith("Z"))
                    self.assertEqual("deleted_utc" in row, deleted)
                    self.assertNotIn("is_original", row)
                    self.assertNotIn("message", row)
            self.assertEqual(len(set(found)), 35)
            self.assertEqual(set(found), expected[deleted])
            flagship = page_with_one_ownership_batch(
                lambda deleted=deleted: self.request(
                    "alice", "items", trashed=deleted, category_id=SAVED_CATEGORY_ID
                )
            )
            self.assertFalse(expected[deleted] & {row["id"] for row in flagship["entries"]})

        self.create("bob", "Flagship changed between Note pages")
        stale = note("items", **options, cursor=first["next_cursor"])
        self.assertEqual(stale, {"product": "Note", "status": "stale"})
        self.assertEqual(len(note("items", **options)["entries"]), 32)
        print(
            f"Mixed Library offline baseline: categories {elapsed_categories:.1f} ms, "
            f"Saved two pages {elapsed_pages[0]:.1f} ms, Deleted two pages {elapsed_pages[1]:.1f} ms."
        )

    def test_note_write_receipts_are_bound_to_product_and_original_operation(self):
        flagship = self.prepare(
            "alice",
            "create",
            dict(name="Pending Flagship", category_id=SAVED_CATEGORY_ID, message=self.message),
        )[0]["token"]
        flagship_row = self.create("alice", "Flagship outside the batch")["id"]
        signals = []
        self.repository._refresh_notify = signals.append

        def note(op, *, actor="alice", **fields):
            payload = json.dumps(dict(version=2, op=op, product="Note", **fields))
            return json.loads(
                dispatch(self.repository, self.authority, self.actors[actor], payload, Fence())
            )["result"]

        samples = json.loads(
            (ROOT / "tests/fixtures/note-library-samples-v1.json").read_text(encoding="utf-8")
        )["boards"]
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            note("reconcile", token=flagship)
        for sample in samples:
            policy = self.request("alice", "policy")
            args = dict(
                command="create",
                generation=policy["generation"],
                collection=policy["collection"],
                arguments=dict(
                    name=sample["name"], category_id=SAVED_CATEGORY_ID, message=sample["frame"]
                ),
            )
            prepared = note("prepare", **args)
            token = prepared["token"]
            with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                self.request("alice", "reconcile", token=token)
            committed = note(
                "execute", **args, token=token, confirmed=prepared["confirmation_required"]
            )
            self.repository = ConnectedLibraryRepository(self.repository.database._path, self.text)
            self.repository.validate_startup()
            self.repository._refresh_notify = signals.append
            self.assertEqual(note("reconcile", token=token), committed)
            identity, revision = committed["references"][0]
            self.assertEqual(
                note("get", identity=identity, expected_revision=revision)["message"],
                sample["frame"],
            )
            self.assertEqual(note("execute", **args, token=token, confirmed=False), committed)
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                note("reconcile", actor="bob", token=token)
        self.assertEqual(note("categories")["counts"]["active"], "3")
        self.assertEqual(signals, [("note_library",)] * len(samples))
        own = note("items", include_permissions=True)["entries"][0]
        peer = next(
            row
            for row in note("items", actor="bob", include_permissions=True)["entries"]
            if row["id"] == own["id"]
        )
        for action in ("can_rename", "can_recategorize", "can_delete", "can_privacy"):
            self.assertTrue(own[action])
            self.assertFalse(peer[action])
        policy = self.request("alice", "policy")
        change = dict(
            command="set_privacy",
            generation=policy["generation"],
            collection=policy["collection"],
            arguments=self.item_arguments(own) | {"private": True},
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            note("prepare", actor="bob", **change)
        prepared = note("prepare", **change)
        receipt = note("execute", **change, token=prepared["token"], confirmed=False)
        self.assertEqual(note("reconcile", token=prepared["token"]), receipt)
        self.assertNotIn(own["id"], {row["id"] for row in note("items", actor="bob")["entries"]})
        item = next(
            row
            for row in note("items", include_permissions=True)["entries"]
            if row["id"] == own["id"]
        )
        self.assertTrue(item["private"])
        destination_category = self.execute("admin", "add_category", {"name": "Note destination"})[
            "references"
        ][0][0]
        policy = self.request("alice", "policy")
        edit = dict(
            command="edit",
            generation=policy["generation"],
            collection=policy["collection"],
            arguments=self.item_arguments(item)
            | {"name": "Renamed Note", "category_id": destination_category},
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            note("prepare", actor="bob", **edit)
        prepared = note("prepare", **edit)
        original_item = note("get", identity=item["id"])
        with patch.object(LibraryRecords, "item", side_effect=AssertionError("Board frame opened")):
            edited = note("execute", **edit, token=prepared["token"], confirmed=False, delta=1)
        (entry,) = edited["delta"]["entries"]
        self.assertEqual(edited["references"], [[item["id"], entry["revision"]]])
        self.assertEqual(
            (entry["name"], entry["category_id"]), ("Renamed Note", destination_category)
        )
        self.assertTrue(entry["frame_unchanged"])
        self.assertNotIn("message", entry)
        self.assertEqual(entry["ownership"], original_item["ownership"])
        self.assertEqual(note("items")["entries"][entry["position"]]["id"], item["id"])
        self.assertEqual(
            note("reconcile", token=prepared["token"]),
            {key: value for key, value in edited.items() if key != "delta"},
        )
        item = note("get", identity=item["id"], expected_revision=entry["revision"])
        self.assertEqual(item["message"], original_item["message"])
        for command, deleted in (("delete", True), ("restore", False)):
            policy = self.request("alice", "policy")
            args = dict(
                command=command,
                generation=policy["generation"],
                collection=policy["collection"],
                arguments=self.item_arguments(item),
            )
            prepared = note("prepare", **args)
            execute = args | dict(
                token=prepared["token"], confirmed=prepared["confirmation_required"]
            )
            with patch.object(
                self.repository, "_after_commit", side_effect=OSError("synthetic reply loss")
            ):
                with self.assertRaises(LibraryStorageError):
                    note("execute", **execute)
            self.repository = ConnectedLibraryRepository(self.repository.database._path, self.text)
            self.repository.validate_startup()
            receipt = note("reconcile", token=prepared["token"])
            self.assertEqual(note("execute", **execute), receipt)
            item = note("get", identity=item["id"])
            self.assertEqual(item["trashed"], deleted)
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            self.request("alice", "reconcile", token=token)
        ids = [row["id"] for row in note("items")["entries"]][:2]

        def batch(command, identities):
            policy = self.request("alice", "policy")
            return dict(
                command=command,
                generation=policy["generation"],
                collection=policy["collection"],
                arguments=dict(identities=identities, generation=policy["generation"]),
            )

        for foreign in (flagship_row, CANDLE):
            with self.assertRaisesRegex(LibraryError, "item_missing"):
                note("prepare", **batch("delete_selected", [ids[0], foreign]))
        self.assertEqual(note("categories")["counts"]["active"], "3")

        for command in ("delete_selected", "restore_selected", "delete_selected", "purge_selected"):
            args = batch(command, ids)
            prepared = note("prepare", **args)
            if command == "purge_selected":
                self.assertTrue(prepared["confirmation_required"])
                with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
                    note("execute", **args, token=prepared["token"], confirmed=False)
            receipt = note("execute", **args, token=prepared["token"], confirmed=True)
            self.assertEqual(
                receipt,
                dict(generation=str(int(args["generation"]) + 1), references=[], affected=2),
            )
            self.assertEqual(note("reconcile", token=prepared["token"]), receipt)
        counts = note("categories")["counts"]
        self.assertEqual((counts["active"], counts["deleted"]), ("1", "0"))
        self.assertEqual(self.request("alice", "get", identity=flagship_row)["id"], flagship_row)
        remaining = note("items")["entries"][0]
        original = note("get", identity=remaining["id"])
        same_name_flagship = self.create("alice", original["name"])["id"]
        self.assertEqual(note("find_name", name=original["name"])["ids"], [original["id"]])
        self.assertEqual(
            self.request("alice", "find_name", name=original["name"])["ids"], [same_name_flagship]
        )
        policy = self.request("alice", "policy")
        for product, expected in (("Note", original["id"]), ("Flagship", same_name_flagship)):
            with self.subTest(product=product):
                lookup = dict(name=original["name"], include_detail=True)
                if product == "Note":
                    lookup["product"] = product
                found = self.request("alice", "find_name", **lookup)
                self.assertEqual(found["generation"], policy["generation"])
                point = self.request(
                    "alice",
                    "get",
                    identity=expected,
                    **({"product": "Note"} if product == "Note" else {}),
                )
                self.assertEqual(found["entry"], point)
                with patch.object(self.repository, "_board_detail", side_effect=AssertionError):
                    self.assertIsNone(self.request("bob", "find_name", **lookup)["entry"])

        overwrite = dict(
            command="overwrite",
            generation=policy["generation"],
            collection=policy["collection"],
            arguments=self.item_arguments(original) | {"message": samples[0]["frame"]},
        )
        prepared = note("prepare", **overwrite)
        self.assertFalse(prepared["confirmation_required"])
        receipt = note(
            "execute",
            **overwrite,
            token=prepared["token"],
            confirmed=prepared["confirmation_required"],
        )
        self.assertEqual(note("reconcile", token=prepared["token"]), receipt)
        updated, archived = receipt["references"]
        self.assertEqual(updated, [original["id"], str(int(original["revision"]) + 1)])
        self.assertNotEqual(updated[0], archived[0])
        self.assertEqual(archived[1], "1")
        recovery = note("get", identity=archived[0])
        self.assertTrue(recovery["trashed"])
        self.assertEqual(recovery["message"], original["message"])
        transfer = dict(
            command="overwrite",
            generation=self.generation(),
            collection=policy["collection"],
            arguments=dict(
                identity=updated[0],
                revision=updated[1],
                message=samples[0]["frame"],
                transfer_ownership=True,
            ),
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            note("prepare", actor="bob", **transfer)
        prepared = note("prepare", actor="owner", **transfer)
        self.assertTrue(prepared["confirmation_required"])
        with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
            note("execute", actor="owner", **transfer, token=prepared["token"], confirmed=False)
        result = note("execute", actor="owner", **transfer, token=prepared["token"], confirmed=True)
        self.assertEqual(note("reconcile", actor="owner", token=prepared["token"]), result)
        self.assertEqual(result["references"][0], [updated[0], str(int(updated[1]) + 1)])
        role_state = self.roles.read()
        with closing(self.repository.database._connect(readonly=True)) as connection:
            owners = [
                connection.execute(
                    "SELECT owner_group FROM item_ownership WHERE id=?", (identity,)
                ).fetchone()[0]
                for identity, _ in result["references"]
            ]
        self.assertEqual(
            owners, [role_state["computers"][actor]["group"] for actor in ("owner", "alice")]
        )
        identity, revision = result["references"][0]
        self.verify_note_copy_and_tags(note, identity, revision, policy["collection"])
        self.repository.validate_startup()

    def verify_note_copy_and_tags(self, note, identity, revision, collection):
        with closing(self.repository.database._connect(readonly=True)) as connection:
            lineage = connection.execute(
                "SELECT lineage FROM item_ownership WHERE id=?", (identity,)
            ).fetchone()[0]
        for command, fields in (
            ("set_tags", {"tags": ["CopiedTag"]}),
            ("copy", {"name": "Independent Note copy", "category_id": SAVED_CATEGORY_ID}),
        ):
            request = dict(
                command=command,
                generation=self.generation(),
                collection=collection,
                arguments=dict(identity=identity, revision=revision, **fields),
            )
            if command == "set_tags":
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    note("prepare", actor="bob", **request)
            prepared = note("prepare", actor="owner", **request)
            with patch.object(
                self.repository, "_after_commit", side_effect=OSError("synthetic lost reply")
            ):
                with self.assertRaises(LibraryStorageError):
                    note(
                        "execute",
                        actor="owner",
                        **request,
                        token=prepared["token"],
                        confirmed=prepared["confirmation_required"],
                    )
            source = self.repository.database._path
            self.repository = ConnectedLibraryRepository(source, self.text)
            self.repository.validate_startup()
            receipt = note("reconcile", actor="owner", token=prepared["token"])
            updated, revision = receipt["references"][0]
            self.assertEqual(updated == identity, command == "set_tags")
            if command == "copy":
                self.assertEqual(revision, "1")
            with closing(self.repository.database._connect(readonly=True)) as connection:
                tags = connection.execute(
                    "SELECT display FROM item_tag_keys WHERE id=?", (updated,)
                ).fetchall()
                actual_lineage = connection.execute(
                    "SELECT lineage FROM item_ownership WHERE id=?", (updated,)
                ).fetchone()[0]
            self.assertEqual(tags, [("CopiedTag",)])
            self.assertEqual(actual_lineage == lineage, command == "set_tags")

    def test_legacy_wire_reads_and_writes_are_flagship_scoped_in_a_mixed_library(self):
        outcome = self.execute("alice", "add_category", {"name": "Mixed boards"})
        category_id = outcome["references"][0][0]
        outcome = self.execute(
            "alice",
            "create",
            dict(name="Flagship record", category_id=category_id, message=self.message),
        )
        flagship_id = outcome["references"][0][0]

        def note_request(op, *, actor="alice", **fields):
            payload = json.dumps(dict(version=2, op=op, product="Note", **fields))
            return json.loads(
                dispatch(self.repository, self.authority, self.actors[actor], payload, Fence())
            )["result"]

        with closing(self.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            generation = connection.execute("SELECT generation FROM collection").fetchone()[0]
            records = self.repository._records(connection, generation)
            commands = LibraryMutations(
                records, new_id=self.repository.new_id, now=self.repository.now
            )
            note = commands.create("Note record", category_id, NoteMessage.blank())
            records.assign(note, Ownership(None, None, False, note.id))
            next_note = commands.create("Another Note", category_id, NoteMessage.blank())
            owner = records.ownership(flagship_id)
            records.assign(next_note, replace(owner, private=True, lineage=next_note.id))
            write_tags(records, next_note.id, HashtagSet(["NoteTag"]))
            archived = commands.create("Archived Note", category_id, NoteMessage.blank())
            records.assign(archived, replace(owner, private=False, lineage=archived.id))
            commands.delete(archived.id, archived.revision)
            connection.execute("UPDATE collection SET generation=generation+1 WHERE singleton=1")
            connection.execute("COMMIT")
        self.repository.validate_startup()
        collection = self.request("alice", "policy")["collection"]
        page = self.request(
            "alice", "items", category_id=category_id, presentation=True, include_categories=True
        )
        self.assertEqual([row["id"] for row in page["entries"]], [flagship_id])
        categories = {row["id"]: row for row in page["category_page"]["entries"]}
        self.assertEqual(categories[category_id]["active_count"], "1")
        note_page = note_request("items", category_id=category_id, limit=1)
        self.assertEqual(note_page["product"], "Note")
        self.assertEqual(note_page["entries"][0]["id"], next_note.id)
        cursor = note_page["next_cursor"]
        self.assertEqual(cursor["scope"][-1], "Note")
        self.assertEqual(
            note_request("items", category_id=category_id, limit=1, cursor=cursor)["entries"][0][
                "id"
            ],
            note.id,
        )
        self.assertEqual(note_request("categories")["counts"]["active"], "2")
        self.assertEqual(note_request("categories", actor="bob")["counts"]["active"], "1")
        self.assertEqual(note_request("categories")["counts"]["deleted"], "1")
        self.assertEqual(note_request("items", trashed=True)["entries"][0]["id"], archived.id)
        self.assertEqual(self.request("alice", "items", trashed=True)["entries"], [])
        self.assertEqual(note_request("get", identity=note.id)["device_type"], "Note")
        generation = self.generation()
        details = note_request(
            "get_boards",
            identities=[next_note.id, note.id],
            generation=generation,
            frame_format="palette-v1",
        )
        self.assertEqual([row["id"] for row in details["entries"]], [next_note.id, note.id])
        self.assertEqual([row["tags"] for row in details["entries"]], [["NoteTag"], []])
        for item in details["entries"]:
            packed = item["message"]
            plain = note_request("get", identity=item["id"])["message"]
            self.assertEqual(packed["format"], "palette-v1")
            self.assertEqual(
                [
                    packed["palette"][index]
                    for index in base64.b64decode(packed["cells"], validate=True)
                ],
                [value for row in plain["bits"] for value in row],
            )
        self.assertEqual(details["remaining_ids"], [])
        with patch(
            "custom_components.vestahome.library_records.decode_board_frame",
            side_effect=AssertionError("Note metadata could not decode a stored frame"),
        ):
            metadata = note_request(
                "get_boards",
                identities=[next_note.id, note.id],
                generation=generation,
                metadata_only=True,
            )
        self.assertEqual([row["id"] for row in metadata["entries"]], [next_note.id, note.id])
        self.assertTrue(
            all(
                row["device_type"] == "Note" and "message" not in row for row in metadata["entries"]
            )
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            note_request(
                "get_boards", actor="bob", identities=[note.id, next_note.id], generation=generation
            )
        with self.assertRaisesRegex(LibraryError, "item_missing"):
            note_request("get_boards", identities=[note.id, flagship_id], generation=generation)
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            note_request("get_boards", identities=[note.id], generation="0")
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            note_request("get", actor="bob", identity=next_note.id)
        with self.assertRaisesRegex(LibraryError, "item_missing"):
            note_request("get", identity=flagship_id)
        with self.assertRaisesRegex(LibraryError, "item_missing"):
            note_request("get", identity=CANDLE)
        with self.assertRaisesRegex(LibraryError, "item_missing"):
            note_request("get_boards", identities=[note.id, CANDLE], generation=generation)
        with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
            self.request("alice", "items", category_id=category_id, cursor=cursor)
        metadata = self.request(
            "alice",
            "metadata_items",
            collection=collection,
            trashed=False,
            limit=64,
            cursor=None,
            tags=[],
            match_all=True,
        )
        self.assertNotIn(note.id, [row["id"] for row in metadata["items"]])
        for op, args in (
            ("get", {"identity": note.id}),
            ("get_boards", {"identities": [flagship_id, note.id], "generation": self.generation()}),
        ):
            with self.subTest(op=op), self.assertRaisesRegex(LibraryError, "item_missing"):
                self.request("alice", op, **args)
        with self.assertRaisesRegex(LibraryError, "item_missing"):
            self.prepare("alice", "delete", dict(identity=note.id, revision=str(note.revision)))

        flagship = self.request("alice", "get", identity=flagship_id)
        self.execute("alice", "delete", self.item_arguments(flagship))
        deleted = self.request("alice", "get", identity=flagship_id)
        self.assertTrue(deleted["trashed"])
        self.execute("alice", "restore", self.item_arguments(deleted))
        self.assertFalse(self.request("alice", "get", identity=flagship_id)["trashed"])
        category = self.request("alice", "get_category", identity=category_id)
        self.execute(
            "controller",
            "delete_category",
            dict(
                identity=category_id,
                revision=category["revision"],
                generation=self.generation(),
                disposition="delete",
            ),
            confirmed=True,
        )
        self.assertTrue(self.request("alice", "get", identity=flagship_id)["trashed"])
        with closing(self.repository.database._connect(readonly=True)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT revision,trashed FROM items WHERE id=?", (note.id,)
                ).fetchone(),
                (note.revision + 1, 1),
            )

    def test_current_backup_preserves_flagship_ownership_and_receipts(self):
        source = self.directory / "library.sqlite3"
        destination = self.directory / "product-library.sqlite3"
        args = dict(
            name="Private board",
            category_id=SAVED_CATEGORY_ID,
            message=self.message,
            private=True,
        )
        prepared, generation = self.prepare("alice", "create", args)
        committed = self.request(
            "alice",
            "execute",
            command="create",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        item_id = committed["references"][0][0]
        original = self.request("alice", "get", identity=item_id)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("bob", "get", identity=item_id)
        outcome = self.request("alice", "reconcile", token=prepared["token"])
        pending, _ = self.prepare("alice", "create", args | {"name": "Pending board"})
        before = source.read_bytes()

        self.assertEqual(self.repository.backup(destination).generation, int(self.generation()))
        with self.assertRaisesRegex(LibraryStorageError, "backup_already_exists"):
            self.repository.backup(destination)
        self.assertEqual(source.read_bytes(), before)
        prior_generation = self.generation()
        with closing(sqlite3.connect(source)) as old, closing(sqlite3.connect(destination)) as new:
            for table in (
                "items",
                "item_ownership",
                "receipts",
                "catalog_overlays",
                "connected_board_savers",
            ):
                self.assertEqual(
                    old.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall(),
                    new.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall(),
                    table,
                )
            operations = old.execute(
                "SELECT * FROM connected_operations ORDER BY sequence"
            ).fetchall()
            self.assertEqual(
                operations,
                new.execute("SELECT * FROM connected_operations ORDER BY sequence").fetchall(),
            )
        self.repository = ConnectedLibraryRepository(destination, self.text)
        self.repository.validate_startup()
        self.assertEqual(self.generation(), prior_generation)
        self.assertEqual(self.request("alice", "get", identity=item_id), original)
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), outcome)
        self.assertIsNone(self.request("alice", "reconcile", token=pending["token"]))
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("bob", "get", identity=item_id)
        with closing(self.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("UPDATE items SET device_type='Note' WHERE id=?", (item_id,))
            with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                self.repository._validate_connection(connection)
            connection.execute(
                "UPDATE items SET payload=? WHERE id=?", (NoteMessage.blank().to_json(), item_id)
            )
            self.repository._validate_connection(connection)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    "UPDATE items SET device_type='NoteArray' WHERE id=?", (item_id,)
                )
            connection.execute("ROLLBACK")

    def test_saved_board_batch_soft_delete_projects_55_compact_rows_and_preserves_survivor(self):
        survivor = self.create(name="Keep me")
        boards = [self.create(name=f"Delete test {index}") for index in range(55)]
        before = self.request("alice", "categories")["counts"]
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
        deleted = self.request("alice", "categories")["counts"]
        self.assertEqual(int(deleted["saved_active"]), int(before["saved_active"]) - 55)
        self.assertEqual(int(deleted["saved_deleted"]), int(before["saved_deleted"]) + 55)

    def test_oversized_board_restore_delta_keeps_the_committed_receipt(self):
        board = self.create()
        self.execute("alice", "delete", self.item_arguments(board))
        args = {"identities": [board["id"]], "generation": self.generation()}
        with patch("custom_components.vestahome.connected_library_wire.MAX_BYTES", 256):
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
        before = self.request("alice", "categories")["counts"]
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
        restored = self.request("alice", "categories")["counts"]
        self.assertEqual(int(restored["saved_active"]), int(before["saved_active"]) + 2)
        self.assertEqual(int(restored["saved_deleted"]), int(before["saved_deleted"]) - 2)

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
            confirmed=True,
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
        ):
            with self.subTest(command=command):
                result = self.execute_with_delta(
                    "alice",
                    command,
                    dict(identity=identity, revision=revision, **fields),
                    confirmed=True,
                )
                entries = result["delta"]["entries"]
                self.assertEqual(len(entries), 1)
                self.assertEqual(entries[0]["id"], identity)
                revision = entries[0]["revision"]

    def test_single_board_lifecycle_projects_exact_receipts_and_recovers_without_replay(self):
        for product in ("Flagship", "Note"):
            board = self.create_product_board("alice", product, product)
            scope = {"product": product} if product == "Note" else {}
            for command in ("delete", "restore", "delete", "purge"):
                with self.subTest(product=product, command=command):
                    request = dict(
                        command=command,
                        arguments=self.item_arguments(board),
                        generation=self.generation(),
                        **scope,
                    )
                    prepared = self.request("alice", "prepare", **request)
                    self.assertEqual(prepared["confirmation_required"], command == "purge")
                    token = prepared["token"]
                    request.update(token=token, delta=1)
                    if command == "purge":
                        with self.assertRaisesRegex(
                            LibraryError, "connected_confirmation_required"
                        ):
                            self.request("alice", "execute", **request, confirmed=False)
                        current = self.request("alice", "get", identity=board["id"], **scope)
                        self.assertEqual(current["revision"], board["revision"])
                        self.assertIsNone(self.request("alice", "reconcile", token=token, **scope))
                    receipt = self.request(
                        "alice", "execute", **request, confirmed=command == "purge"
                    )
                    entries = receipt.pop("delta")["entries"]
                    if command == "purge":
                        self.assertEqual(entries, [])
                        self.assertEqual(receipt["references"], [])
                    else:
                        self.assertEqual(len(entries), 1)
                        entry = entries[0]
                        self.assertEqual(entry["id"], board["id"])
                        self.assertEqual(entry["device_type"], product)
                        self.assertEqual(entry["trashed"], command == "delete")
                        self.assertEqual(receipt["references"], [[entry["id"], entry["revision"]]])
                        board = entry
                    self.repository = ConnectedLibraryRepository(
                        self.repository.database._path, self.text
                    )
                    self.repository.validate_startup()
                    self.assertEqual(
                        receipt, self.request("alice", "reconcile", token=token, **scope)
                    )
                    self.assertEqual(self.generation(), receipt["generation"])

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
        with self.assertRaises(LibraryError):
            dispatch(
                self.repository,
                self.authority,
                self.actors["alice"],
                '{"op":"categories"}',
                Fence(),
            )
        with self.assertRaises(LibraryError):
            self.repository.query(None, {"op": "get", "identity": CANDLE})
        self.assertFalse(hasattr(self.repository, "get"))
        self.assertFalse(hasattr(self.repository, "page_items"))
        self.assertFalse(hasattr(self.repository, "page_categories"))
        installation = catalog_installation(self.repository.database._path)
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

    def test_server_filters_raw_private_reads_and_rejects_foreign_mutations(self):
        alice = self.create(private=True)
        for actor in ("bob", "owner", "admin"):
            for presentation in (False, True):
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.request(actor, "get", identity=alice["id"], presentation=presentation)
                page = self.request(actor, "items", presentation=presentation)
                self.assertNotIn(alice["id"], json.dumps(page))
                categories = self.request(actor, "categories", presentation=presentation)
                saved = next(row for row in categories["entries"] if row["id"] == SAVED_CATEGORY_ID)
                self.assertEqual(saved["active_count"], "0")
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
        for actor in ("alice", "controller"):
            self.assertEqual(self.request(actor, "get", identity=alice["id"]), alice)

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
        archive_id = result["references"][1][0]
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("owner", "get", identity=archive_id)
        archived = self.request("alice", "get", identity=archive_id)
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

    def test_board_copy_privacy_and_owner_match_across_products(self):
        for product in ("Flagship", "Note"):
            with self.subTest(product=product):
                fields = {"product": "Note"} if product == "Note" else {}
                source = self.create_product_board("alice", f"Fresh {product}", product)
                self.assertFalse(source["ownership"]["private"])
                private = self._copy_for_group("bob", source, "My private copy", fields, True)
                self.assertNotEqual(
                    private["ownership"]["owner_group"], source["ownership"]["owner_group"]
                )
                self._copy_for_group("bob", private, "Inherited", fields, None)
                self._copy_for_group("bob", private, "Shared", fields, False)
                self.assertEqual(self._exact_board("bob", private, fields), private)
                self._check_private_writes(private, fields)

    def _exact_board(self, actor, item, fields):
        return self.request(
            actor, "get", identity=item["id"], expected_revision=item["revision"], **fields
        )

    def _copy_for_group(self, actor, source, name, fields, choice):
        arguments = self.item_arguments(source) | dict(name=name, category_id=SAVED_CATEGORY_ID)
        if choice is not None:
            arguments["private"] = choice
        operation = dict(
            command="copy", arguments=arguments, generation=self.generation(), **fields
        )
        reviewed = self.request(actor, "prepare", **operation)
        result = self.request(
            actor, "execute", token=reviewed["token"], confirmed=False, **operation
        )
        ((identity, revision),) = result["references"]
        item = dict(id=identity, revision=revision)
        copy = self._exact_board(actor, item, fields)
        expected = source["ownership"]["private"] if choice is None else choice
        self.assertIs(copy["ownership"]["private"], expected)
        self.assertEqual(
            copy["ownership"]["owner_group"],
            self.authority.capture(self.actors[actor]).principal.group,
        )
        self.assertNotEqual(copy["ownership"]["lineage"], source["ownership"]["lineage"])
        self.assertEqual(copy["message"], source["message"])
        for peer in ("alice", "owner", "admin"):
            if expected:
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self._exact_board(peer, item, fields)
            else:
                self.assertEqual(self._exact_board(peer, item, fields)["message"], copy["message"])
        return copy

    def _check_private_writes(self, item, fields):
        generation = self.generation()
        frame = NoteMessage.blank().to_data() if fields else LogicalMessage.blank().to_data()
        frame["bits"][0][0] = "Red"
        overwrite = self.item_arguments(item) | dict(message=frame, transfer_ownership=True)
        copy = self.item_arguments(item) | dict(
            name="Peer copy", category_id=SAVED_CATEGORY_ID, private=False
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request(
                "controller",
                "prepare",
                command="copy",
                arguments=copy,
                generation=generation,
                **fields,
            )
        for actor in ("alice", "owner", "admin"):
            for command, arguments in (("copy", copy), ("overwrite", overwrite)):
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.request(
                        actor,
                        "prepare",
                        command=command,
                        generation=generation,
                        arguments=arguments,
                        **fields,
                    )
        self.assertEqual(self.generation(), generation)
        operation = dict(command="overwrite", arguments=overwrite, generation=generation, **fields)
        # Controller management must preserve Bob's private group even with transfer intent.
        reviewed = self.request("controller", "prepare", **operation)
        self.request("controller", "execute", token=reviewed["token"], confirmed=True, **operation)
        # Lost reply. Reopen the SQLite owner and recover without repeating the write.
        self.repository = ConnectedLibraryRepository(self.directory / "library.sqlite3", self.text)
        self.repository.validate_startup()
        receipt = self.request("controller", "reconcile", token=reviewed["token"], **fields)
        current, archive = receipt["references"]
        self.assertEqual(current[0], item["id"])
        self.assertNotEqual(archive[0], current[0])
        for identity, revision in (current, archive):
            row = self._exact_board("bob", dict(id=identity, revision=revision), fields)
            for actor in ("alice", "owner", "admin"):
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.request(actor, "get", identity=identity, **fields)
                page = self.request(actor, "items", trashed=row["trashed"], **fields)
                self.assertNotIn(identity, json.dumps(page))
            self.assertEqual(row["ownership"], item["ownership"])
            self.assertEqual(row["trashed"], identity == archive[0])
            self.assertEqual(row["message"], item["message"] if row["trashed"] else frame)
        self.assertEqual(int(self.generation()), int(generation) + 1)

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
        role_fixture.set_role(self.roles, value["revision"], group, "Owner", before_commit=live)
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
        role_fixture.set_approval(self.roles, value["revision"], "alice", False, before_commit=live)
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
        with patch.object(self.repository, "_board_detail", side_effect=AssertionError):
            with self.assertRaisesRegex(LibraryError, "duplicate_name"):
                self.request("alice", "find_name", name="Retained title", include_detail=True)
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
