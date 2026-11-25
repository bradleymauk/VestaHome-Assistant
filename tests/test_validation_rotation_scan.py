"""Full admission oracle, boundary corruption and deadline checks in owned stores."""

import unittest
from contextlib import closing
from unittest.mock import patch

from custom_components.vestahome import rotation_validation
from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.library_database import LibraryStorageError
from tools.delete_latency_probe import Fixture
from tools.rotation_validation_probe import point_rows


class ValidationRotationScanTests(unittest.TestCase):
    def test_bounded_rotation_scan_matches_point_admission_across_batch_boundary(self):
        fixture = Fixture(130)
        self.addCleanup(fixture.close)
        expected = fixture.repository.validate_startup()
        with patch.object(rotation_validation, "validate_rows", point_rows):
            self.assertEqual(fixture.repository.validate_startup(), expected)
        self.assertEqual(fixture.repository.validate_startup(), expected)

    def test_both_paths_reject_last_batch_payload_metadata_ownership_and_indexes(self):
        changes = (
            "UPDATE rotations SET payload='{}' WHERE id=?",
            "UPDATE rotations SET name_key=x'0102' WHERE id=?",
            "UPDATE rotations SET revision=revision+1 WHERE id=?",
            "UPDATE rotations SET lineage='invalid' WHERE id=?",
            "DELETE FROM rotation_sources WHERE rotation_id=?",
            "INSERT INTO rotation_tag_keys SELECT id,'extra','Extra' FROM rotations WHERE id=?",
        )
        for sql in changes:
            fixture = Fixture(130)
            try:
                with closing(fixture.repository.database._connect(readonly=False)) as connection:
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
