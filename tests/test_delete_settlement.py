"""Synthetic payload reuse and retained-page continuation, never live data."""

import unittest
from unittest.mock import patch

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryStorageError
from tests.test_connected_library import ConnectedLibraryFixture, live


class DeleteSettlementTests(ConnectedLibraryFixture, unittest.TestCase):
    def transaction(self, operation):
        return self.repository._transaction(
            operation,
            access=self.authority.capture(self.actors["alice"]),
            write=True,
            before_commit=live,
        )

    def test_payload_reuse_is_transaction_local_and_metadata_stays_fresh(self):
        board = self.create()

        def read(catalog):
            first = catalog.records.item(board["id"])
            catalog.connection.execute(
                "UPDATE main.items SET revision=revision+1 WHERE id=?", (board["id"],)
            )
            second = catalog.records.item(board["id"])
            self.assertIs(first.message, second.message)
            self.assertEqual(second.revision, first.revision + 1)

        with patch.object(LogicalMessage, "from_json", wraps=LogicalMessage.from_json) as decode:
            self.transaction(read)
            self.assertEqual(decode.call_count, 1)
            self.request("alice", "get", identity=board["id"])
            self.assertEqual(decode.call_count, 2)

    def test_changed_or_corrupt_payload_never_uses_a_previous_message(self):
        board = self.create()

        def read(catalog):
            records = catalog.records
            before = records.item(board["id"])
            bits = [list(row) for row in before.message.bits]
            bits[0][0] = "A"
            changed = LogicalMessage(bits)
            catalog.connection.execute(
                "UPDATE main.items SET payload=? WHERE id=?", (changed.to_json(), board["id"])
            )
            self.assertEqual(records.item(board["id"]).message, changed)
            for invalid in ('{"version":1,"version":1}', "invalid"):
                catalog.connection.execute(
                    "UPDATE main.items SET payload=? WHERE id=?", (invalid, board["id"])
                )
                with self.assertRaises(LibraryStorageError):
                    records.item(board["id"])

        self.transaction(read)

    def test_decoded_payload_retention_is_bounded(self):
        board = self.create()

        def read(catalog):
            records = catalog.records
            first = records.item(board["id"]).message
            for index in range(12):
                bits = [list(row) for row in first.bits]
                bits[0][index] = "A"
                catalog.connection.execute(
                    "UPDATE main.items SET payload=? WHERE id=?",
                    (LogicalMessage(bits).to_json(), board["id"]),
                )
                records.item(board["id"])
            self.assertLessEqual(len(records._decoded_messages), 8)

        self.transaction(read)

    def test_untouched_first_page_boundary_continues_without_missing_survivors(self):
        for index in range(70):
            self.create(name=f"Continuation {index}")
        before = self.request("alice", "items", category_id=SAVED_CATEGORY_ID, limit=32)
        victims = before["entries"][:3]
        generation = before["generation"]
        for row in victims:
            result = self.execute_with_delta("alice", "delete", self.item_arguments(row))
            self.assertEqual(int(result["generation"]), int(generation) + 1)
            generation = result["generation"]
        cursor = {**before["next_cursor"], "generation": generation}
        retained = before["entries"][3:]
        continuation = []
        while cursor is not None:
            page = self.request(
                "alice", "items", category_id=SAVED_CATEGORY_ID, limit=32, cursor=cursor
            )
            continuation.extend(page["entries"])
            cursor = page["next_cursor"]
        ids = [row["id"] for row in retained + continuation]
        self.assertEqual(len(ids), 67)
        self.assertEqual(len(set(ids)), 67)
        self.assertFalse(set(ids) & {row["id"] for row in victims})
