"""Per-target pre-write reuse retires on SQL changes, rollback and exceptions."""

import unittest
from contextlib import closing, contextmanager
from unittest.mock import patch

from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_names import comparison_key
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_records import LibraryRecords
from tests.test_connected_library import ConnectedLibraryFixture


class BoardMutationReadScopeTests(ConnectedLibraryFixture, unittest.TestCase):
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
