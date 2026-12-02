"""Differential full startup admission over disposable connected fixture files."""

import unittest
from contextlib import closing
from unittest.mock import patch

from custom_components.vestahome import library_validation_items
from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain.hashtags import HashtagSet
from custom_components.vestahome.library_database import LibraryStorageError
from tools.base_validation_probe import point_validation
from tools.delete_latency_probe import Fixture


class ValidationItemScanTests(unittest.TestCase):
    def test_streamed_startup_matches_point_admission_and_preserves_metadata(self):
        fixture = Fixture(64)
        try:
            expected = fixture.repository.validate_startup()
            with patch.object(library_validation_items, "validate_items", point_validation):
                self.assertEqual(fixture.repository.validate_startup(), expected)
            self.assertEqual(fixture.repository.validate_startup(), expected)
        finally:
            fixture.close()

    def test_both_paths_reject_corrupt_payload_metadata_rank_category_and_tag_index(self):
        mutations = (
            ("UPDATE items SET name_key=x'010203' WHERE id=(SELECT id FROM items LIMIT 1)", ()),
            ("UPDATE items SET payload='{}' WHERE id=(SELECT id FROM items LIMIT 1)", ()),
            (
                "UPDATE categories SET name_key=x'010203' WHERE id=(SELECT category_id FROM items LIMIT 1)",
                (),
            ),
            (
                "UPDATE items SET rank=9223372036854775806 WHERE id=(SELECT id FROM items LIMIT 1)",
                (),
            ),
            (
                "UPDATE items SET category_id='11111111-1111-4111-8111-111111111111' WHERE id=(SELECT id FROM items LIMIT 1)",
                (),
            ),
            (
                "INSERT INTO item_tags(id,payload) SELECT id,? FROM items LIMIT 1 ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                (HashtagSet(["Synthetic"]).to_json(),),
            ),
            (
                "UPDATE item_tags SET payload='{' WHERE id=(SELECT id FROM item_tags LIMIT 1)",
                (),
            ),
        )
        for sql, parameters in mutations:
            fixture = Fixture(64)
            try:
                with closing(fixture.repository.database._connect(readonly=False)) as connection:
                    connection.execute("PRAGMA foreign_keys=OFF")
                    connection.execute(sql, parameters)
                for mode in ("point", "scan"):
                    with self.subTest(mode=mode, mutation=mutations.index((sql, parameters))):
                        implementation = (
                            point_validation
                            if mode == "point"
                            else library_validation_items.validate_items
                        )
                        with (
                            patch.object(
                                library_validation_items, "validate_items", implementation
                            ),
                            self.assertRaises(LibraryStorageError),
                        ):
                            fixture.repository.validate_startup()
            finally:
                fixture.close()

    def test_scan_checks_deadline_per_row_and_preserves_original_failure(self):
        fixture = Fixture(64)
        expected = LibraryStorageError("library_validation_incomplete")
        checks = 0

        def check():
            nonlocal checks
            checks += 1
            if checks == 3:
                raise expected

        try:
            with closing(fixture.repository.database._connect(readonly=True)) as connection:
                connection.execute("BEGIN")
                records = ConnectedRecords(connection, 0)
                with self.assertRaises(LibraryStorageError) as caught:
                    library_validation_items.validate_items(records, check, 2**63 - 1)
                self.assertIs(caught.exception, expected)
                self.assertEqual(checks, 3)
                self.assertEqual(connection.execute("SELECT count(*) FROM items").fetchone(), (64,))
        finally:
            fixture.close()

    def test_category_reuse_never_survives_another_admission(self):
        fixture = Fixture(128)
        try:
            with closing(fixture.repository.database._connect(readonly=False)) as connection:
                connection.execute("BEGIN IMMEDIATE")
                records = ConnectedRecords(connection, 0)
                library_validation_items.validate_items(records, lambda: None, 2**63 - 1)
                connection.execute(
                    "UPDATE categories SET name_key=x'010203' WHERE id=(SELECT category_id FROM items LIMIT 1)"
                )
                with self.assertRaises(LibraryStorageError):
                    library_validation_items.validate_items(records, lambda: None, 2**63 - 1)
                connection.rollback()
        finally:
            fixture.close()

    def test_repeated_category_values_are_revalidated_at_the_batch_boundary(self):
        fixture = Fixture(128)
        decode = library_validation_items.category_metadata_fields
        try:
            with (
                closing(fixture.repository.database._connect(readonly=True)) as connection,
                patch.object(
                    library_validation_items, "category_metadata_fields", wraps=decode
                ) as admit,
            ):
                connection.execute("BEGIN")
                library_validation_items.validate_items(
                    ConnectedRecords(connection, 0), lambda: None, 2**63 - 1
                )
                self.assertEqual(admit.call_count, 2)
        finally:
            fixture.close()
