"""Shared Rotation removal through the connected wire and disposable SQLite repository."""

import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import rotation_records
from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_names import comparison_key
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from custom_components.vestahome.library_database import LibraryStorageError
from tests import role_fixture
from tests.test_connected_library import ConnectedLibraryFixture


class RotationCategoryRemovalTests(ConnectedLibraryFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.parent, self.category = str(uuid4()), str(uuid4())
        self.add_folder(self.parent, "Destination", ROOT_ID)
        self.add_folder(self.category, "Remove", self.parent)

    def add_folder(self, identity, name, parent):
        # New folders are top-level only. Trusted restored stores can contain nested folders.
        access = self.authority.capture(self.actors["admin"])

        def restore(catalog):
            catalog.connection.execute(
                "INSERT INTO rotation_categories VALUES(?,?,?,?,1)",
                (identity, name, comparison_key(name).encode("utf-8"), parent),
            )
            catalog.records.changed = True

        self.repository._transaction(restore, write=True, access=access, before_commit=access.check)

    def scope(self, actor="admin"):
        policy = self.request(actor, "policy")
        return {key: policy[key] for key in ("collection", "generation", "policy_revision")}

    def install_guards(self, *triggers):
        # Keep the authenticated schema intact when reopening after the write.
        database = self.repository.database
        connect = database._connect

        def guarded(*, readonly):
            connection = connect(readonly=readonly)
            try:
                if not readonly:
                    for sql in triggers:
                        connection.execute(sql)
                return connection
            except BaseException:
                connection.close()
                raise

        self.enterContext(patch.object(database, "_connect", guarded))

    def forbid_index_writes(self):
        self.install_guards(
            *(
                f"CREATE TEMP TRIGGER reject_{table}_{action} BEFORE {action} ON {table} "
                "BEGIN SELECT RAISE(ABORT,'unexpected index write'); END"
                for table in ("rotation_sources", "rotation_tag_keys")
                for action in ("INSERT", "UPDATE", "DELETE")
            )
        )

    def prepare_edit(self, product, command, arguments, actor="alice"):
        values = dict(command=command, arguments=arguments, generation=self.generation())
        if product == "Note":
            values["product"] = product
        token = self.request(actor, "prepare", **values)["token"]
        return values | {"token": token, "confirmed": False}

    def test_metadata_commands_and_receipts_never_open_retained_content(self):
        members = [(product, self.add_rotation(product)) for product in ("Flagship", "Note")]
        database = self.repository.database
        connect = database._connect
        blocked = []

        def authorize(action, table, column, *_):
            if table == "rotation_definitions" and (
                action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE)
                or action == sqlite3.SQLITE_READ
                and column == "payload"
            ):
                blocked.append(table)
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        def guarded(*, readonly):
            connection = connect(readonly=readonly)
            connection.set_authorizer(authorize)
            return connection

        self.forbid_index_writes()
        with (
            patch.object(database, "_connect", guarded),
            patch.object(rotation_records, "read", side_effect=AssertionError("Unexpected detail")),
        ):
            for product, identity in members:
                for revision, (command, fields) in enumerate(
                    (
                        ("rotation_rename", {"name": "Small edit"}),
                        ("rotation_move", {"category_id": self.parent}),
                        ("rotation_move", {"category_id": self.category}),
                        ("rotation_delete", {}),
                        ("rotation_restore", {}),
                    ),
                    start=1,
                ):
                    args = dict(identity=identity, revision=str(revision), **fields)
                    request = self.prepare_edit(product, command, args)
                    result = self.request("alice", "execute", **request, delta=1)
                    self.assertEqual(result["references"], [[identity, str(revision + 1)]])
                    self.assertEqual(result["delta"]["rotations"][0]["name"], "Small edit")
                for revision, command in enumerate(
                    ("rotation_delete_selected", "rotation_restore_selected"), start=6
                ):
                    args = dict(targets=[dict(identity=identity, revision=str(revision))])
                    request = self.prepare_edit(product, command, args)
                    result = self.request("alice", "execute", **request, delta=1)
                    self.assertEqual(result["delta"]["rotations"][0]["revision"], str(revision + 1))
            _, request = self.removal()
            self.request("admin", "execute", **request, confirmed=True)
        self.assertFalse(blocked)
        self.repository.validate_startup()
        for product, identity in members:
            result = self.read_rotation(product, identity)
            self.assertEqual((result["revision"], result["category_id"]), ("9", self.parent))

    def direct_edit(self, product, command, identity, revision="1", actor="alice", **fields):
        return dict(
            **self.scope(actor),
            command=command,
            nonce=str(uuid4()),
            rejections=2,
            delta=1,
            arguments=dict(identity=identity, revision=revision, **fields),
            **({"product": product} if product == "Note" else {}),
        )

    @staticmethod
    def original_fields(change):
        return {
            k: change[k] for k in ("collection", "generation", "nonce", "product") if k in change
        }

    def measured_edit(self, change):
        # Count calls issued by the Library, excluding connection setup, other
        # databases and SQLite's repeated trace events for triggers.
        database = self.repository.database
        connect = database._connect
        open_connection = sqlite3.connect
        statements = []

        class CountedConnection(sqlite3.Connection):
            def execute(self, sql, *args, **kwargs):
                verb = sql.split(None, 1)[0].upper()
                if self.in_transaction or verb == "BEGIN":
                    statements.append(verb)
                return super().execute(sql, *args, **kwargs)

        def measured_connection(*, readonly):
            def opened(*args, **kwargs):
                return open_connection(*args, **kwargs, factory=CountedConnection)

            with patch.object(sqlite3, "connect", opened):
                return connect(readonly=readonly)

        with (
            patch.object(database, "_connect", measured_connection),
            patch.object(self.roles, "read_authority", wraps=self.roles.read_authority) as reads,
        ):
            result = self.request("alice", "direct", **change)
        # Entry, before commit and before reply. Attribution reuses only the last read.
        self.assertEqual(reads.call_count, 3)
        self.assertEqual(statements.count("BEGIN"), 1)
        self.assertEqual(statements.count("COMMIT"), 1)
        # Include one slot for pruning at the receipt retention boundary.
        self.assertLessEqual(
            len(statements), 18 if change["command"].startswith("rotation_") else 21
        )
        return result

    def test_direct_metadata_edits_preserve_exact_originals_and_deltas_after_restart(self):
        for product in ("Flagship", "Note"):
            destination = self.execute("alice", "add_category", {"name": "Folder " + product})[
                "references"
            ][0][0]
            board = self.create_product_board("alice", "Source", product)["id"]
            rotation = self.add_rotation(product)
            for command, identity, revision, field in (
                ("rename", board, "1", {"name": "Renamed"}),
                ("move", board, "2", {"category_id": destination}),
                ("edit", board, "3", {"category_id": destination, "name": "Combined"}),
                ("rotation_rename", rotation, "1", {"name": "Renamed"}),
                ("rotation_move", rotation, "2", {"category_id": self.parent}),
            ):
                with self.subTest(product=product, command=command):
                    change = self.direct_edit(product, command, identity, revision, **field)
                    result = self.measured_edit(change)
                    self.assertEqual(result["references"], [[identity, str(int(revision) + 1)]])
                    self.assertEqual(result.pop("delta")["generation"], result["generation"])
                    self.repository = ConnectedLibraryRepository(
                        self.directory / "library.sqlite3", self.text
                    )
                    self.repository.validate_startup()
                    lookup = self.original_fields(change)
                    self.assertEqual(self.request("alice", "reconcile_direct", **lookup), result)
                    self.assertEqual(self.request("alice", "direct", **change), result)
                    self.assertEqual(self.generation(), result["generation"])
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        self.request("bob", "reconcile_direct", **lookup)
                    with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                        self.request(
                            "alice",
                            "direct",
                            **(change | {"arguments": change["arguments"] | {"revision": "999"}}),
                        )
                    if product == "Note":
                        lookup.pop("product")
                    else:
                        lookup["product"] = "Note"
                    with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                        self.request("alice", "reconcile_direct", **lookup)

    def test_direct_edits_never_assign_unchanged_indexed_columns(self):
        folder = self.execute("alice", "add_category", {"name": "Destination"})["references"][0][0]
        members = [
            (
                product,
                self.create_product_board("alice", "Before", product),
                self.add_rotation(product),
            )
            for product in ("Flagship", "Note")
        ]
        # UPDATE OF fires for every column in SET, even when storing the same value.
        self.install_guards(
            *(
                f"CREATE TEMP TRIGGER reject_same_{table}_{column} "
                f"BEFORE UPDATE OF {column} ON main.{table} WHEN OLD.{column} IS NEW.{column} "
                f"BEGIN SELECT RAISE(ABORT,'unchanged {column}'); END"
                for table, extra in (
                    ("items", ("captured_utc", "trashed", "deleted_utc")),
                    ("rotations", ("deleted", "deleted_utc")),
                )
                for column in ("name", "name_key", "category_id", *extra)
            )
        )
        for product, board, rotation in members:
            for identity, prefix, destination, origin in (
                (board["id"], "", folder, board["category_id"]),
                (rotation, "rotation_", self.parent, self.category),
            ):
                with self.subTest(product=product, identity=identity):
                    changes = (
                        (prefix + "rename", {"name": "Edited"}),
                        (prefix + "rename", {"name": "EDITED"}),
                        (prefix + "move", {"category_id": destination}),
                        (
                            "rotation_rename" if prefix else "edit",
                            {"name": "Final", "category_id": origin},
                        ),
                    )
                    for revision, (command, fields) in enumerate(changes, 1):
                        request = self.direct_edit(
                            product, command, identity, str(revision), **fields
                        )
                        result = self.request("alice", "direct", **request)
                        self.assertEqual(result["references"], [[identity, str(revision + 1)]])
                        entry = result["delta"]["rotations" if prefix else "entries"][0]
                        for key, value in fields.items():
                            self.assertEqual(entry[key], value)

    def test_direct_rejections_require_fresh_authority_and_never_bypass_review(self):
        for product in ("Flagship", "Note"):
            identity = self.add_rotation(product)
            for actor, code, override in (
                ("bob", "connected_unauthorized", {}),
                ("admin", "connected_confirmation_required", {}),
                ("alice", "stale_generation", {"generation": "0"}),
                ("alice", "connected_policy_changed", {"policy_revision": "999"}),
                ("alice", "stale_revision", {"revision": "999"}),
            ):
                change = self.direct_edit(
                    product, "rotation_rename", identity, actor=actor, name="Refused"
                )
                if "revision" in override:
                    change["arguments"].update(override)
                else:
                    change.update(override)
                before = self.repository.database._path.read_bytes()
                self.assertEqual(
                    self.request(actor, "direct", **change),
                    dict(nonce=change["nonce"], rejection=code),
                )
                self.assertEqual(self.repository.database._path.read_bytes(), before)
            current = self.direct_edit(product, "rotation_move", identity, category_id=self.parent)
            for invalid in (
                {"command": "rotation_delete"},
                {"confirmed": True},
                {"token": {}},
                {"policy_revision": None},
            ):
                with self.assertRaises(LibraryError):
                    self.request("alice", "direct", **(current | invalid))
            self.assertEqual(self.read_rotation(product, identity)["revision"], "1")

    def test_direct_edits_recheck_live_roles_before_commit_and_before_reply(self):
        def change_policy(*_):
            value = self.roles.read()
            group = value["computers"]["alice"]["group"]
            role = "Admin" if value["groups"][group] == "User" else "User"
            role_fixture.set_role(
                self.roles, value["revision"], group, role, before_commit=lambda: None
            )

        for product in ("Flagship", "Note"):
            board = self.create_product_board("alice", "Before", product)["id"]
            for command, identity in (
                ("rename", board),
                ("rotation_rename", self.add_rotation(product)),
            ):
                for stage in ("_before_commit", "_after_commit"):
                    with self.subTest(product=product, command=command, stage=stage):
                        change = self.direct_edit(product, command, identity, name="After")
                        with (
                            patch.object(self.repository, stage, side_effect=change_policy),
                            self.assertRaisesRegex(LibraryError, "connected_policy_changed"),
                        ):
                            self.request("alice", "direct", **change)
                        self.repository = ConnectedLibraryRepository(
                            self.directory / "library.sqlite3", self.text
                        )
                        self.repository.validate_startup()
                        with patch.object(
                            self.repository, "execute", side_effect=AssertionError("resend")
                        ):
                            original = self.request(
                                "alice", "reconcile_direct", **self.original_fields(change)
                            )
                        if stage == "_before_commit":
                            self.assertIsNone(original)
                        else:
                            self.assertEqual(original["references"], [[identity, "2"]])

    def test_direct_precommit_rollback_fences_delayed_dispatch_and_lost_reply_recovers_once(self):
        for product in ("Flagship", "Note"):
            identity = self.add_rotation(product)
            change = self.direct_edit(product, "rotation_rename", identity, name="Settled")
            before = self.repository.database._path.read_bytes()
            with (
                patch.object(self.repository, "_before_commit", side_effect=OSError("interrupt")),
                self.assertRaises(LibraryStorageError),
            ):
                self.request("alice", "direct", **change)
            self.assertEqual(self.repository.database._path.read_bytes(), before)
            self.assertIsNone(
                self.request("alice", "reconcile_direct", **self.original_fields(change))
            )
            with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
                self.request("alice", "direct", **change)
            change["nonce"] = str(uuid4())
            with (
                patch.object(self.repository, "_after_commit", side_effect=OSError("lost")),
                self.assertRaises(LibraryStorageError),
            ):
                self.request("alice", "direct", **change)
            self.repository = ConnectedLibraryRepository(
                self.directory / "library.sqlite3", self.text
            )
            self.repository.validate_startup()
            with patch.object(self.repository, "execute", side_effect=AssertionError("resend")):
                original = self.request("alice", "reconcile_direct", **self.original_fields(change))
            self.assertEqual(original["references"], [[identity, "2"]])
            self.assertEqual(self.read_rotation(product, identity)["name"], "Settled")
            with self.assertRaisesRegex(LibraryError, "operation_expired"):
                self.request(
                    "alice",
                    "reconcile_direct",
                    **(self.original_fields(change) | {"nonce": str(uuid4())}),
                )

    def add_rotation(self, product, *, deleted=False, private=False, folder=None):
        frame = NoteMessage.blank() if product == "Note" else LogicalMessage.blank()
        definition = BoardRotation(
            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2)),
            product=product,
        )
        identity = str(uuid4())
        arguments = dict(
            identity=identity,
            revision="0",
            name="Synthetic " + identity,
            category_id=folder or self.category,
            definition=rotation_json.to_data(definition),
            private=private,
            tags=["Music", "Evening"],
        )
        for command in ["rotation_save", "rotation_delete"] if deleted else ["rotation_save"]:
            self.request("alice", "execute", **self.prepare_edit(product, command, arguments))
            arguments = dict(identity=identity, revision="1")
        return identity

    def read_rotation(self, product, identity):
        return self.request(
            "alice",
            "rotation_get",
            collection=self.scope()["collection"],
            product=product,
            identity=identity,
        )

    def folders(self):
        page = self.request(
            "admin",
            "rotation_categories",
            collection=self.scope()["collection"],
            limit=32,
            cursor=None,
        )
        return {entry["id"]: entry for entry in page["entries"]}

    def review(self, product, actor="admin"):
        return self.request(
            actor,
            "rotation_category_review",
            product=product,
            category_id=self.category,
            **self.scope(actor),
        )

    def removal(self, product="Flagship"):
        values = dict(
            **self.scope(),
            command="rotation_delete_category",
            arguments=dict(identity=self.category, revision="1"),
        )
        if product == "Note":
            values["product"] = product
        prepared = self.request("admin", "prepare", **values)
        del values["policy_revision"]
        return prepared["confirmation_required"], values | {"token": prepared["token"]}

    def assert_removal(self, product, members, child=None):
        self.forbid_index_writes()
        before = {key: self.read_rotation(*key) for key in members}
        folders = self.folders()
        scope = self.scope()
        counts = dict(rotations=len(members), folders=int(child is not None))
        with patch(
            "custom_components.vestahome.rotation_records.read",
            side_effect=AssertionError("Review must use metadata only"),
        ):
            for rail in ("Flagship", "Note"):
                self.assertEqual(
                    self.review(rail), scope | counts | {"category": folders[self.category]}
                )
                page = self.request(
                    "admin",
                    "rotation_category_counts",
                    collection=scope["collection"],
                    product=rail,
                    limit=32,
                    cursor=None,
                )
                entry = next(row for row in page["entries"] if row["id"] == self.category)
                self.assertEqual(
                    entry["active_count"],
                    sum(kind == rail and not row["trashed"] for (kind, _), row in before.items()),
                )
        required, request = self.removal(product)
        self.assertEqual(required, any(counts.values()))
        if required:
            with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
                self.request("admin", "execute", **request, confirmed=False)
        self.assertEqual(self.scope(), scope)
        self.assertEqual(self.folders(), folders)
        self.assertEqual({key: self.read_rotation(*key) for key in members}, before)
        receipt = self.request("admin", "execute", **request, confirmed=required, delta=1)
        self.assertEqual(receipt.pop("delta")["rotation_category_counts"], counts)
        self.assertEqual(receipt["generation"], str(int(scope["generation"]) + 1))
        self.repository = ConnectedLibraryRepository(self.directory / "library.sqlite3", self.text)
        self.repository.validate_startup()
        original = {"token": request["token"]}
        if product == "Note":
            original["product"] = product
        self.assertEqual(self.request("admin", "reconcile", **original), receipt)
        del folders[self.category]
        if child:
            folders[child].update(parent=self.parent, revision="2")
        self.assertEqual(self.folders(), folders)
        for key, row in before.items():
            row.update(category_id=self.parent, revision=str(int(row["revision"]) + 1))
            self.assertEqual(self.read_rotation(*key), row)

    def test_rename_and_recategorize_keep_indexes_authority_and_exact_originals(self):
        members = [(kind, self.add_rotation(kind)) for kind in ("Flagship", "Note")]
        self.forbid_index_writes()
        originals = []
        for product, identity in members:
            before = self.read_rotation(product, identity)
            args = dict(
                identity=identity,
                revision=before["revision"],
                name="Renamed",
                category_id=self.parent,
                definition=before["definition"],
            )
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.prepare_edit(product, "rotation_save", args, actor="bob")
            stale = self.prepare_edit(product, "rotation_save", args | {"name": "Stale"})
            request = self.prepare_edit(product, "rotation_save", args)
            result = self.request("alice", "execute", **request, delta=1)
            delta = result.pop("delta")
            self.assertTrue(delta["definition_unchanged"])
            self.assertEqual(result["references"], [[identity, "2"]])
            (row,) = delta["rotations"]
            self.assertEqual((row["name"], row["category_id"]), ("Renamed", self.parent))
            self.assertEqual(row["tags"], before["tags"])
            with self.assertRaisesRegex(LibraryError, "stale_generation"):
                self.request("alice", "execute", **stale)
            with self.assertRaisesRegex(LibraryError, "stale_revision"):
                self.prepare_edit(product, "rotation_save", args)
            before.update(name="Renamed", category_id=self.parent, revision="2")
            originals.append((product, identity, before, request["token"], result, stale["token"]))

        generation = self.generation()
        self.repository = ConnectedLibraryRepository(self.directory / "library.sqlite3", self.text)
        self.repository.validate_startup()
        for product, identity, expected, token, result, stale in originals:
            scope = {"product": product} if product == "Note" else {}
            self.assertEqual(self.request("alice", "reconcile", token=token, **scope), result)
            self.assertIsNone(self.request("alice", "reconcile", token=stale, **scope))
            self.assertEqual(self.read_rotation(product, identity), expected)
        self.assertEqual(self.generation(), generation)

    def test_name_only_and_combined_edits_require_authority_and_recover_exact_original(self):
        members = [(kind, self.add_rotation(kind)) for kind in ("Flagship", "Note")]
        self.forbid_index_writes()
        for product, identity in members:
            scope = {"product": product} if product == "Note" else {}
            before = self.read_rotation(product, identity)
            for revision, name in enumerate(("New title", "Moved title"), start=1):
                args = dict(identity=identity, revision=str(revision), name=name)
                if revision == 2:
                    args["category_id"] = self.parent
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.prepare_edit(product, "rotation_rename", args, actor="bob")
                with self.assertRaises(LibraryError):
                    self.prepare_edit(
                        product, "rotation_rename", args | {"definition": before["definition"]}
                    )
                request = self.prepare_edit(product, "rotation_rename", args)
                receipt = self.request("alice", "execute", **request, delta=1)
                delta = receipt.pop("delta")
                self.assertTrue(delta["definition_unchanged"])
                self.assertEqual(receipt["references"], [[identity, str(revision + 1)]])
                self.assertEqual(delta["rotations"][0]["name"], name)
                self.repository = ConnectedLibraryRepository(
                    self.directory / "library.sqlite3", self.text
                )
                self.repository.validate_startup()
                self.assertEqual(
                    self.request("alice", "reconcile", token=request["token"], **scope), receipt
                )
                with self.assertRaisesRegex(LibraryError, "stale_revision"):
                    self.prepare_edit(product, "rotation_rename", args)
                before.update(
                    name=name,
                    category_id=args.get("category_id", self.category),
                    revision=str(revision + 1),
                )
                self.assertEqual(self.read_rotation(product, identity), before)

    def test_compact_peer_moves_retain_tagged_definitions_in_both_products(self):
        members = {
            kind: [self.add_rotation(kind) for _ in range(2)] for kind in ("Flagship", "Note")
        }
        self.forbid_index_writes()
        for product, identities in members.items():
            base = self.generation()
            expected = []
            for identity in identities:
                args = dict(identity=identity, revision="1", category_id=self.parent)
                request = self.prepare_edit(product, "rotation_move", args)
                receipt = self.request("alice", "execute", **request, delta=1)
                self.assertTrue(receipt["delta"]["definition_unchanged"])
                expected.append(dict(id=identity, revision="2", category_id=self.parent))
            delta = self.request(
                "alice",
                "library_peer_delta",
                **self.scope("alice"),
                **({"product": product} if product == "Note" else {}),
                base_generation=base,
                compact_moves=True,
                rotation_metadata=True,
            )["delta"]
            self.assertEqual(delta["moves"]["kind"], "rotations")
            self.assertCountEqual(delta["moves"]["rows"], expected)

    def test_single_transition_edit_still_archives_the_prior_definition(self):
        for product in ("Flagship", "Note"):
            identity = self.add_rotation(product)
            before = self.read_rotation(product, identity)
            definition = before["definition"]
            entries = list(definition["entries"])
            entries[1] = entries[1] | {
                "transition": dict(strategy="column", step_size=1, step_interval_ms=None)
            }
            args = dict(
                identity=identity,
                revision="1",
                name="Edited",
                category_id=self.parent,
                definition=definition | {"entries": entries},
            )
            request = self.prepare_edit(product, "rotation_save", args)
            receipt = self.request("alice", "execute", **request, delta=1)
            self.assertNotIn("definition_unchanged", receipt["delta"])
            current, archived = receipt["references"]
            self.assertEqual(current, [identity, "2"])
            self.assertEqual(
                self.read_rotation(product, identity)["definition"], args["definition"]
            )
            recovery = self.read_rotation(product, archived[0])
            self.assertTrue(recovery["trashed"])
            self.assertEqual(recovery["definition"], definition)
            self.assertEqual(recovery["tags"], before["tags"])

    def test_stale_second_member_rolls_back_the_first_and_the_category_receipt(self):
        members = [(kind, self.add_rotation(kind)) for kind in ("Flagship", "Note")]
        before = {key: self.read_rotation(*key) for key in members}
        scope, folders = self.scope(), self.folders()
        _, request = self.removal()
        # Simulate the optimistic UPDATE finding no second matching row.
        self.install_guards(
            "CREATE TEMP TRIGGER stale_member BEFORE UPDATE OF category_id ON rotations "
            "WHEN EXISTS (SELECT 1 FROM rotations WHERE category_id=NEW.category_id) "
            "BEGIN SELECT RAISE(IGNORE); END"
        )
        with self.assertRaises(LibraryStorageError):
            self.request("admin", "execute", **request, confirmed=True)
        self.repository = ConnectedLibraryRepository(self.directory / "library.sqlite3", self.text)
        self.repository.validate_startup()
        self.assertIsNone(self.request("admin", "reconcile", token=request["token"]))
        self.assertEqual(self.scope(), scope)
        self.assertEqual(self.folders(), folders)
        self.assertEqual({key: self.read_rotation(*key) for key in members}, before)

    def test_reparent_preserves_large_retained_members_but_move_keeps_its_wire_limit(self):
        identity = self.add_rotation("Flagship")
        access = self.authority.capture(self.actors["alice"])

        def retain(catalog):
            saved = rotation_records.read(catalog.records, identity)
            entry = saved.definition.entries[0]
            definition = BoardRotation(tuple(replace(entry, id=uuid4()) for _ in range(200)))
            large = replace(saved, definition=definition)
            self.assertGreater(len(large.to_json()), rotation_records.MUTATION_LIMIT)
            return rotation_records.write(catalog.records, large, creator="alice", lineage=identity)

        large = self.repository._transaction(
            retain, write=True, access=access, before_commit=access.check
        )
        self.forbid_index_writes()
        args = dict(identity=identity, revision="1", category_id=self.parent)
        move = self.prepare_edit("Flagship", "rotation_move", args)
        with self.assertRaisesRegex(LibraryError, "rotation_too_large"):
            self.request("alice", "execute", **move)
        self.assertIsNone(self.request("alice", "reconcile", token=move["token"]))
        _, request = self.removal()
        self.request("admin", "execute", **request, confirmed=True)
        self.repository = ConnectedLibraryRepository(self.directory / "library.sqlite3", self.text)
        self.repository.validate_startup()
        with closing(self.repository.database._connect(readonly=True)) as connection:
            current = rotation_records.read(ConnectedRecords(connection, 0), identity)
        self.assertEqual(current, replace(large, revision=2, category_id=self.parent))

    def test_corrupt_sources_block_rename_move_and_category_removal_without_repair(self):
        requests = []
        for product in ("Flagship", "Note"):
            identity = self.add_rotation(product)
            row = self.read_rotation(product, identity)
            requests.append((product, identity, row["definition"]))
        edits = []
        for product, identity, definition in requests:
            args = dict(identity=identity, revision="1", category_id=self.parent)
            save = args | dict(name="Rename", definition=definition)
            edits.append(("alice", self.prepare_edit(product, "rotation_save", save)))
            edits.append(("alice", self.prepare_edit(product, "rotation_move", args)))
        _, removal = self.removal()
        edits.append(("admin", removal | {"confirmed": True}))
        with closing(self.repository.database._connect(readonly=False)) as connection:
            connection.execute("DELETE FROM rotation_sources")
        before = self.repository.database._path.read_bytes()
        for actor, request in edits:
            with self.assertRaises(LibraryStorageError):
                self.request(actor, "execute", **request)
            scope = {"product": request["product"]} if "product" in request else {}
            self.assertIsNone(self.request(actor, "reconcile", token=request["token"], **scope))
            self.assertEqual(self.repository.database._path.read_bytes(), before)

    def test_flagship_removal_sees_only_note_member(self):
        self.assert_removal("Flagship", [("Note", self.add_rotation("Note"))])

    def test_note_removal_sees_only_deleted_flagship_member(self):
        self.assert_removal("Note", [("Flagship", self.add_rotation("Flagship", deleted=True))])

    def test_mixed_members_and_child_commit_once_without_moving_descendants(self):
        child = str(uuid4())
        self.add_folder(child, "Child", self.category)
        grandchild = self.add_rotation("Note", folder=child)
        unchanged = self.read_rotation("Note", grandchild)
        members = [
            (product, self.add_rotation(product, deleted=deleted))
            for product in ("Flagship", "Note")
            for deleted in (True, False)
        ]
        self.assert_removal("Note", members, child)
        self.assertEqual(self.read_rotation("Note", grandchild), unchanged)

    def test_child_alone_requires_confirmation(self):
        child = str(uuid4())
        self.add_folder(child, "Child", self.category)
        self.assert_removal("Flagship", [], child)

    def test_empty_category_needs_no_confirmation(self):
        self.assert_removal("Flagship", [])

    def test_private_deleted_member_denies_entire_review_and_preparation(self):
        self.add_rotation("Flagship")
        identity = self.add_rotation("Note", private=True, deleted=True)
        scope, folders = self.scope(), self.folders()
        for product in ("Flagship", "Note"):
            with self.assertRaisesRegex(LibraryError, "^connected_unauthorized$"):
                self.review(product)
            with self.assertRaisesRegex(LibraryError, "^connected_unauthorized$"):
                self.removal(product)
        self.assertEqual(self.scope(), scope)
        self.assertEqual(self.folders(), folders)
        self.assertEqual(self.read_rotation("Note", identity)["category_id"], self.category)

    def test_adding_a_member_invalidates_an_empty_reservation(self):
        self.assertEqual(self.review("Flagship")["rotations"], 0)
        required, request = self.removal()
        self.assertFalse(required)
        identity = self.add_rotation("Note")
        scope = self.scope()
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            self.request("admin", "execute", **request, confirmed=True)
        self.assertEqual(self.scope(), scope)
        self.assertEqual(self.read_rotation("Note", identity)["category_id"], self.category)

    def test_rename_invalidates_the_review_and_old_revision_even_with_fresh_generation(self):
        identity = self.add_rotation("Flagship")
        reviewed = self.review("Note")
        self.execute(
            "admin",
            "rotation_update_category",
            dict(identity=self.category, name="Renamed", revision="1", parent=self.parent),
        )
        scope = self.scope()
        with self.assertRaisesRegex(LibraryError, "stale_generation"):
            self.request(
                "admin",
                "rotation_category_review",
                category_id=self.category,
                **(scope | {"generation": reviewed["generation"]}),
            )
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.removal("Note")
        self.assertEqual(self.scope(), scope)
        self.assertEqual(self.read_rotation("Flagship", identity)["category_id"], self.category)

    def test_partial_member_write_rolls_back_with_no_original_after_reopening(self):
        members = [(kind, self.add_rotation(kind)) for kind in ("Flagship", "Note")]
        before = {key: self.read_rotation(*key) for key in members}
        scope, folders = self.scope(), self.folders()
        _, request = self.removal()
        self.install_guards(
            "CREATE TEMP TRIGGER interrupt_member AFTER UPDATE OF category_id ON rotations "
            "BEGIN SELECT RAISE(ABORT,'interrupted'); END"
        )
        with self.assertRaises(LibraryStorageError):
            self.request("admin", "execute", **request, confirmed=True)
        self.repository = ConnectedLibraryRepository(self.directory / "library.sqlite3", self.text)
        self.repository.validate_startup()
        self.assertIsNone(self.request("admin", "reconcile", token=request["token"]))
        self.assertEqual(self.scope(), scope)
        self.assertEqual(self.folders(), folders)
        self.assertEqual({key: self.read_rotation(*key) for key in members}, before)

    def test_lost_category_permission_rejects_preparation_and_commit(self):
        identity = self.add_rotation("Note")
        old = self.scope()
        self.assertEqual(self.review("Note")["rotations"], 1)
        _, request = self.removal()

        def revoke(current):
            current["groups"][current["computers"]["admin"]["group"]] = "User"

        self.roles.change(self.roles.read()["revision"], revoke, lambda: None)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.review("Note")
        token = request.pop("token")
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            self.request("admin", "prepare", **request, policy_revision=old["policy_revision"])
        with self.assertRaisesRegex(LibraryError, "connected_policy_changed"):
            self.request("admin", "execute", **request, token=token, confirmed=True)
        self.assertEqual(self.generation(), old["generation"])
        self.assertEqual(self.read_rotation("Note", identity)["category_id"], self.category)
