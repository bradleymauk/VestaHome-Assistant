"""Chronological metadata pages survive reopen and ignore carousel ordering."""

import unittest
from datetime import UTC, datetime, timedelta

from test_catalog_mutations import CatalogMutationFixture
from test_catalog_storage import CANDLE

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_database import LibraryStorageError


class LibraryRecencyTests(CatalogMutationFixture, unittest.TestCase):
    def test_old_catalog_is_rejected_without_automatic_upgrade_or_reset(self):
        path = self.fresh()
        self.corrupt(path, "PRAGMA user_version=5")
        before = path.read_bytes()
        with self.assertRaisesRegex(LibraryStorageError, "unsupported_library_schema"):
            CatalogRepository(path, self.text).validate_startup()
        self.assertEqual(path.read_bytes(), before)

    def run_command(self, store, command, *args):
        token = store.prepare(command, *args)
        return store.execute(token, command, *args)

    def test_saved_and_deleted_metadata_are_chronological_after_reopen(self):
        path = self.fresh()
        instant = datetime(2026, 1, 1, tzinfo=UTC)
        store = CatalogRepository(path, self.text, new_id=self.new_id, now=lambda: instant)
        store.validate_startup()
        ids = []
        for index in range(3):
            instant += timedelta(microseconds=1)
            result = self.run_command(
                store, "create", f"Board {index}", SAVED_CATEGORY_ID, LogicalMessage.blank()
            )
            ids.append(result.references[0][0])
        page = store.page_items(users_only=True, include_details=True, recent=True, limit=2)
        self.assertEqual([entry.id for entry in page.entries], ids[:0:-1])
        tail = store.page_items(
            users_only=True, include_details=True, recent=True, limit=2, cursor=page.next_cursor
        )
        self.assertEqual([entry.id for entry in tail.entries], ids[:1])
        self.assertEqual(
            store.page_items(
                users_only=True,
                include_details=True,
                recent=True,
                limit=2,
                cursor=tail.previous_cursor,
                backwards=True,
            ).entries,
            page.entries,
        )
        for identity in reversed(ids):
            instant += timedelta(seconds=1)
            self.run_command(store, "delete", identity, store.get(identity).revision)
        original = store.get_original(CANDLE)[1]
        instant += timedelta(seconds=1)
        self.run_command(
            store, "hide_original", CANDLE, original.revision, store.page_items().generation
        )
        reopened = CatalogRepository(path, self.text)
        reopened.validate_startup()
        deleted = reopened.page_items(trashed=True, include_details=True, recent=True)
        self.assertEqual([entry.id for entry in deleted.entries], [CANDLE, *ids])
        self.assertEqual(deleted.entries[0].deleted_utc, instant.isoformat().replace("+00:00", "Z"))
        with self.assertRaisesRegex(LibraryError, "invalid_page_cursor"):
            reopened.page_items(users_only=True, cursor=page.next_cursor)


if __name__ == "__main__":
    unittest.main()
