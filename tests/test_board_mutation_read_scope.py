"""Per-target pre-write reuse retires on SQL changes, rollback and exceptions."""

import unittest
from contextlib import closing, contextmanager, nullcontext
from unittest.mock import patch

from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_names import comparison_key
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import ConnectedLibraryFixture


class BoardMutationReadScopeTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_edits_share_one_scoped_review_then_read_back_current_metadata_without_frames(self):
        reads = []
        read = ConnectedRecords.read_board_edit

        def observed(records, identity, *, presentation=False):
            row = read(records, identity, presentation=presentation)
            reads.append((presentation, row.metadata["revision"]))
            return row

        folder = self.execute("alice", "add_category", {"name": "Moved"})["references"][0][0]
        for product in ("Flagship", "Note"):
            scope = {"product": "Note"} if product == "Note" else {}
            other = {} if scope else {"product": "Note"}
            board = self.create_product_board("alice", "Same name", product)
            self.create_product_board("bob", "Before it", product)
            # A faulty writer that skips the scoped view must still hit the SQL product fence.
            access = self.authority.capture(self.actors["alice"])
            with (
                self.repository.note_scope() if other else nullcontext(),
                self.assertRaisesRegex(LibraryError, "invalid_operation"),
            ):
                self.repository._transaction(
                    lambda catalog, key=board["id"]: catalog.connection.execute(
                        "UPDATE main.items SET revision=revision+1 WHERE id=?", (key,)
                    ),
                    access=access,
                    write=True,
                    before_commit=access.check,
                    command="rename",
                )
            self.assertEqual(
                self.request("alice", "get", identity=board["id"], **scope)["revision"],
                board["revision"],
            )
            for command, change in (
                ("rename", {"name": "New name"}),
                ("move", {"category_id": folder}),
                ("edit", {"name": "Both", "category_id": board["category_id"]}),
            ):
                with self.subTest(product=product, command=command):
                    policy = self.request("alice", "policy")
                    request = dict(
                        command=command,
                        collection=policy["collection"],
                        generation=policy["generation"],
                        arguments=self.item_arguments(board) | change,
                    )
                    with self.assertRaisesRegex(LibraryError, "item_missing"):
                        self.request("alice", "prepare", **request, **other)
                    prepared = self.request("alice", "prepare", **request, **scope)
                    reads.clear()
                    with (
                        patch.object(ConnectedRecords, "read_board_edit", observed),
                        patch.object(
                            LibraryRecords, "item", side_effect=AssertionError("Frame read")
                        ),
                        patch.object(
                            LibraryRecords, "item_metadata", side_effect=AssertionError("Reread")
                        ),
                    ):
                        result = self.request(
                            "alice",
                            "execute",
                            **request,
                            **scope,
                            token=prepared["token"],
                            confirmed=False,
                            delta=1,
                        )
                    old = int(board["revision"])
                    self.assertEqual(reads, [(False, old), (True, old + 1)])
                    (entry,) = result["delta"]["entries"]
                    current = self.request("alice", "get", identity=board["id"], **scope)
                    rows = self.request("alice", "items", **scope)["entries"]
                    self.assertEqual(rows[entry["position"]]["id"], board["id"])
                    for key in ("id", "name", "category_id", "revision", "tags", "last_saver"):
                        self.assertEqual(entry[key], current[key])
                    self.assertEqual(entry["ownership"], board["ownership"])
                    self.assertTrue(entry["frame_unchanged"])
                    self.assertEqual(current["message"], board["message"])
                    board = current

    def test_edit_scope_discards_generation_and_link_evidence_after_sql_changes(self):
        board = self.create()
        access = self.authority.capture(self.actors["alice"])

        def intervene(catalog):
            records = catalog.records
            original = records.item_metadata(board["id"])
            original.pop("order")
            self.assertIn("order", records.item_metadata(board["id"]))
            self.assertIsNotNone(records.reviewed_edit)
            catalog.guard()
            records.connection.execute("SAVEPOINT simulated")
            records.connection.execute("UPDATE collection SET generation=generation+1")
            self.assertIsNone(records.reviewed_edit)
            with self.assertRaisesRegex(LibraryError, "stale_generation"):
                catalog.linked(board["id"])
            records.connection.execute("ROLLBACK TO simulated")
            self.assertIsNone(records.reviewed_edit)
            self.assertIsNone(catalog.linked(board["id"]))
            records.connection.execute("RELEASE simulated")

        self.repository._transaction(
            intervene, access=access, write=True, before_commit=access.check, command="rename"
        )

    @contextmanager
    def records(self):
        with closing(self.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield ConnectedRecords(connection, 1)
            finally:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")

    def test_unchanged_reads_reuse_validated_input_only_for_one_scope(self):
        board = self.create()
        with self.records() as records:
            with records.board_mutation_read_scope():
                first = records.item(board["id"])
                self.assertIs(records.item(board["id"]), first)
                self.assertIs(records.ownership(board["id"]), records.ownership(board["id"]))
                self.assertIsNone(records._detail_read_cache)
            self.assertIsNone(records._mutation_read_cache)
            with records.board_mutation_read_scope():
                self.assertEqual(records.item(board["id"]), first)
                self.assertIsNot(records.item(board["id"]), first)

    def test_any_sql_change_disables_reuse_for_the_rest_of_the_target(self):
        board = self.create()
        with self.records() as records, records.board_mutation_read_scope():
            before = records.item(board["id"])
            records.ownership(board["id"])
            records.connection.execute(
                "UPDATE items SET revision=revision+1 WHERE id=?", (board["id"],)
            )
            after = records.item(board["id"])
            self.assertEqual(after.revision, before.revision + 1)
            self.assertIsNot(records.item(board["id"]), after)
            records.connection.execute(
                "UPDATE item_ownership SET private=1 WHERE id=?", (board["id"],)
            )
            self.assertEqual(records.ownership(board["id"])[2], 1)

    def test_category_changes_and_corruption_cannot_be_hidden_by_reuse(self):
        board = self.create()
        with self.records() as records, records.board_mutation_read_scope():
            records.item(board["id"])
            records.connection.execute(
                "UPDATE categories SET name=?,name_key=? WHERE id=?",
                ("Changed", comparison_key("Changed").encode(), board["category_id"]),
            )
            self.assertEqual(records.category_state(board["category_id"])[0].name, "Changed")
            records.connection.execute(
                "UPDATE items SET payload=? WHERE id=?", ("not json", board["id"])
            )
            with self.assertRaises(LibraryStorageError):
                records.item(board["id"])

    def test_savepoint_rollback_never_reuses_a_post_write_value(self):
        board = self.create()
        with self.records() as records, records.board_mutation_read_scope():
            before = records.item(board["id"])
            records.connection.execute("SAVEPOINT synthetic")
            records.connection.execute(
                "UPDATE items SET revision=revision+1 WHERE id=?", (board["id"],)
            )
            self.assertEqual(records.item(board["id"]).revision, before.revision + 1)
            records.connection.execute("ROLLBACK TO synthetic")
            self.assertEqual(records.item(board["id"]), before)
            records.connection.execute("RELEASE synthetic")

    def test_scopes_reject_nesting_and_release_on_failure_or_transaction_end(self):
        board = self.create()
        with self.records() as records:
            with self.assertRaisesRegex(RuntimeError, "Synthetic"):
                with records.board_mutation_read_scope():
                    records.item(board["id"])
                    for context in (
                        records.board_mutation_read_scope,
                        records.board_detail_read_scope,
                    ):
                        with self.assertRaises(LibraryStorageError), context():
                            self.fail("Nested cache entered")
                    raise RuntimeError("Synthetic")
            self.assertIsNone(records._mutation_read_cache)
            with records.board_detail_read_scope():
                with self.assertRaises(LibraryStorageError), records.board_mutation_read_scope():
                    self.fail("Nested cache entered")
            records.connection.execute("ROLLBACK")
            with self.assertRaises(LibraryStorageError), records.board_mutation_read_scope():
                self.fail("Unowned transaction entered")

    def test_failed_second_target_rolls_back_first_and_releases_all_scopes(self):
        boards = [self.create(name=f"Target {index}") for index in range(2)]
        args = dict(identities=[row["id"] for row in boards], generation=self.generation())
        prepared, generation = self.prepare("alice", "delete_selected", args)
        write, retained = LibraryRecords.write_item_lifecycle, []

        def fail(records, item, expected_revision):
            retained.append(records)
            if len(retained) == 2:
                raise LibraryError("invalid_operation")
            return write(records, item, expected_revision)

        with (
            patch.object(LibraryRecords, "write_item_lifecycle", fail),
            self.assertRaises(LibraryError),
        ):
            self.request(
                "alice",
                "execute",
                command="delete_selected",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
                delta=1,
            )
        self.assertEqual(len(retained), 2)
        self.assertTrue(all(records._mutation_read_cache is None for records in retained))
        self.assertIsNone(self.request("alice", "reconcile", token=prepared["token"]))
        for row in boards:
            current = self.request("alice", "get", identity=row["id"])
            self.assertFalse(current["trashed"])
            self.assertEqual(current["revision"], row["revision"])
