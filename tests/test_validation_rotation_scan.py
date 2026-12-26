"""Full admission oracle, boundary corruption and deadline checks in owned stores."""

import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from custom_components.vestahome import rotation_validation
from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.library_database import LibraryStorageError
from tools.delete_latency_probe import Fixture
from tools.rotation_validation_probe import point_rows


class ValidationRotationScanTests(unittest.TestCase):
    def test_fresh_schema_bounds_board_and_rotation_tags_and_checks_categories(self):
        fixture = Fixture(32)
        self.addCleanup(fixture.close)
        with closing(fixture.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            board = fixture.ids[0]
            rotation = connection.execute("SELECT id FROM rotations LIMIT 1").fetchone()[0]
            connection.executemany(
                "INSERT INTO item_tag_keys VALUES(?,?,?,?)",
                [
                    (board, key.lower(), key, slot)
                    for slot, key in enumerate(("One", "Two", "Three", "Four", "Five"))
                ],
            )
            connection.executemany(
                "INSERT INTO rotation_tag_keys VALUES(?,?,?,?)",
                [
                    (rotation, key.lower(), key, slot)
                    for slot, key in enumerate(("One", "Two", "Three", "Four", "Five"))
                ],
            )
            for sql, identity in (
                (
                    "INSERT INTO item_tag_keys VALUES(?,'six','Six',5)",
                    board,
                ),
                (
                    "INSERT INTO rotation_tag_keys VALUES(?,'six','Six',5)",
                    rotation,
                ),
                (
                    "UPDATE rotation_definitions SET payload=json_set(payload,'$.tags',json('[]')) WHERE rotation_id=?",
                    rotation,
                ),
                ("UPDATE items SET category_id='missing-category' WHERE id=?", board),
                ("UPDATE rotations SET category_id='missing-category' WHERE id=?", rotation),
                ("UPDATE rotations SET product='Note' WHERE id=?", rotation),
                ("UPDATE rotations SET product='Unknown' WHERE id=?", rotation),
            ):
                with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(sql, (identity,))
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM item_tag_keys WHERE id=?", (board,)
                ).fetchone(),
                (5,),
            )
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM rotation_tag_keys WHERE rotation_id=?",
                    (rotation,),
                ).fetchone(),
                (5,),
            )
            connection.rollback()

    def test_bounded_rotation_scan_matches_point_admission_across_batch_boundary(self):
        fixture = Fixture(130)
        self.addCleanup(fixture.close)
        expected = fixture.repository.validate_startup()
        with patch.object(rotation_validation, "validate_rows", point_rows):
            self.assertEqual(fixture.repository.validate_startup(), expected)
        self.assertEqual(fixture.repository.validate_startup(), expected)

    def test_both_paths_reject_last_batch_payload_metadata_ownership_and_indexes(self):
        changes = (
            "UPDATE rotation_definitions SET payload='{}' WHERE rotation_id=?",
            "UPDATE rotations SET entry_count=entry_count+1 WHERE id=?",
            "UPDATE rotations SET definition_bytes=definition_bytes+1 WHERE id=?",
            "DELETE FROM rotation_definitions WHERE rotation_id=?",
            "UPDATE rotations SET name_key=x'0102' WHERE id=?",
            "UPDATE rotations SET revision=0 WHERE id=?",
            "UPDATE rotations SET product='Note' WHERE id=?",
            "UPDATE rotations SET lineage='invalid' WHERE id=?",
            "DELETE FROM rotation_sources WHERE rotation_id=?",
            "INSERT INTO rotation_tag_keys SELECT id,'wrong','Extra',0 FROM rotations WHERE id=?",
            "INSERT INTO rotation_tag_keys SELECT id,'extra','Extra',5 FROM rotations WHERE id=?",
            "UPDATE rotation_definitions SET payload=json_set(payload,'$.tags',json('[]')) WHERE rotation_id=?",
        )
        for sql in changes:
            fixture = Fixture(130)
            try:
                with closing(fixture.repository.database._connect(readonly=False)) as connection:
                    # Corrupt a disposable database below the live FK and CHECK guards.
                    connection.execute("PRAGMA foreign_keys=OFF")
                    connection.execute("PRAGMA ignore_check_constraints=ON")
                    identity = tuple(connection.execute("SELECT id FROM rotations"))[-1][0]
                    connection.execute(sql, (identity,))
                for implementation in (point_rows, rotation_validation.validate_rows):
                    with self.subTest(sql=changes.index(sql), validator=implementation.__name__):
                        with patch.object(rotation_validation, "validate_rows", implementation):
                            with self.assertRaises(LibraryStorageError):
                                fixture.repository.validate_startup()
            finally:
                fixture.close()

    def test_deadline_failure_is_preserved_and_cursor_retires_without_changes(self):
        fixture = Fixture(130)
        self.addCleanup(fixture.close)
        expected = LibraryStorageError("library_validation_incomplete")
        checks = 0

        def check():
            nonlocal checks
            checks += 1
            if checks == 3:
                raise expected

        with closing(fixture.repository.database._connect(readonly=True)) as connection:
            connection.execute("BEGIN")
            with self.assertRaises(LibraryStorageError) as caught:
                rotation_validation.validate_rows(ConnectedRecords(connection, 0), check)
            self.assertIs(caught.exception, expected)
            self.assertEqual(connection.execute("SELECT count(*) FROM rotations").fetchone(), (65,))
