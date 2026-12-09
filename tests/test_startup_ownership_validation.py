"""Fresh startup ownership admission over disposable role-bound stores."""

import sqlite3
import unittest
from contextlib import closing

from custom_components.vestahome.library_database import LibraryStorageError
from tests.test_connected_library import ConnectedLibraryFixture


class StartupOwnershipValidationTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_lineage_rejects_a_different_owner_creator_or_unowned_member(self):
        first = self.create(name="First")
        second = self.create(name="Second")
        third = self.create(actor="bob", name="Third")
        path = self.repository.database._path
        with closing(sqlite3.connect(path)) as connection:
            lineage = connection.execute(
                "SELECT lineage FROM item_ownership WHERE id=?", (first["id"],)
            ).fetchone()[0]
            alternate_owner = connection.execute(
                "SELECT owner_group FROM item_ownership WHERE id=?", (third["id"],)
            ).fetchone()[0]
            connection.execute(
                "UPDATE item_ownership SET lineage=? WHERE id=?", (lineage, second["id"])
            )
            connection.commit()
        self.repository.validate_startup()
        for assignment, args in (
            ("owner_group=?", (alternate_owner,)),
            ("creator_computer=?", ("bob",)),
            ("owner_group=NULL,creator_computer=NULL,private=0", ()),
        ):
            with self.subTest(assignment=assignment), closing(sqlite3.connect(path)) as connection:
                connection.execute("SAVEPOINT ownership")
                connection.execute(
                    f"UPDATE item_ownership SET {assignment} WHERE id=?", (*args, second["id"])
                )
                with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                    self.repository._validate_connection(connection)
                connection.execute("ROLLBACK TO ownership")
                connection.execute("RELEASE ownership")
        self.repository.validate_startup()

    def test_changed_ownership_is_revalidated_and_rejection_does_not_write(self):
        item = self.create(private=True)
        path = self.repository.database._path
        with closing(sqlite3.connect(path)) as connection:
            original = connection.execute(
                "SELECT owner_group,creator_computer,private,lineage FROM item_ownership WHERE id=?",
                (item["id"],),
            ).fetchone()
        self.repository.validate_startup()
        cases = (
            ("NOT-A-UUID", original[1], 1, original[3]),
            ("AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA", original[1], 1, original[3]),
            (original[0], "invalid creator", 1, original[3]),
            (original[0], original[1], 1, "00000000-0000-0000-0000-000000000000"),
            (original[0], original[1], 1, "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA"),
            (None, original[1], 0, original[3]),
            (None, None, 1, original[3]),
        )
        for values in cases:
            with self.subTest(values=values):
                with closing(sqlite3.connect(path)) as connection:
                    connection.execute("PRAGMA ignore_check_constraints=ON")
                    connection.execute(
                        "UPDATE item_ownership SET owner_group=?,creator_computer=?,private=?,lineage=? WHERE id=?",
                        (*values, item["id"]),
                    )
                    connection.commit()
                before = path.read_bytes()
                with self.assertRaisesRegex(LibraryStorageError, "invalid_library_store"):
                    self.repository.validate_startup()
                self.assertEqual(before, path.read_bytes())
        with closing(sqlite3.connect(path)) as connection:
            connection.execute(
                "UPDATE item_ownership SET owner_group=?,creator_computer=?,private=?,lineage=? WHERE id=?",
                (*original, item["id"]),
            )
            connection.commit()
        self.repository.validate_startup()

    def test_unowned_row_requires_no_creator_and_no_privacy(self):
        item = self.create()
        with closing(sqlite3.connect(self.repository.database._path)) as connection:
            connection.execute(
                "UPDATE item_ownership SET owner_group=NULL,creator_computer=NULL,private=0 WHERE id=?",
                (item["id"],),
            )
            connection.commit()
        self.repository.validate_startup()
