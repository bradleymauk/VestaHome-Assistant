"""Synthetic read projections retain action-specific authority without payloads."""

import unittest
from unittest.mock import patch

from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.domain.library import LibraryError
from tests.test_connected_library import ConnectedLibraryFixture


class BulkBoardPermissionTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_64_128_200_board_lifecycles_keep_64_target_transactions_and_receipts(self):
        boards = [self.create(name=f"Bulk {index}") for index in range(200)]
        survivor = self.create(name="Survivor")
        with self.assertRaises(LibraryError):
            self.prepare(
                "alice",
                "delete_selected",
                {
                    "identities": [row["id"] for row in boards[:65]],
                    "generation": self.generation(),
                },
            )
        for size in (64, 128, 200):
            identities = [row["id"] for row in boards[:size]]
            with self.subTest(size=size):
                for command in ("delete_selected", "restore_selected"):
                    for start in range(0, size, 64):
                        batch = identities[start : start + 64]
                        arguments = dict(identities=batch, generation=self.generation())
                        prepared, generation = self.prepare("alice", command, arguments)
                        result = self.request(
                            "alice",
                            "execute",
                            command=command,
                            arguments=arguments,
                            generation=generation,
                            token=prepared["token"],
                            confirmed=False,
                            delta=1,
                        )
                        self.assertEqual(result["affected"], len(batch))
                        receipt = self.request("alice", "reconcile", token=prepared["token"])
                        self.assertEqual(receipt["affected"], len(batch))
                        self.assertEqual(receipt["generation"], result["generation"])
                self.assertFalse(self.request("alice", "get", identity=survivor["id"])["trashed"])
                self.assertTrue(
                    all(
                        not self.request("alice", "get", identity=row)["trashed"]
                        for row in identities
                    )
                )
        with self.assertRaises(LibraryError):
            self.prepare(
                "alice",
                "delete_selected",
                dict(identities=[row["id"] for row in boards[:65]], generation=self.generation()),
            )

    def page(self, actor, **options):
        return self.request(
            actor,
            "items",
            presentation=True,
            include_details=True,
            include_permissions=True,
            users_only=True,
            **options,
        )

    def test_permissions_are_metadata_only_and_do_not_change_portable_pages(self):
        own = self.create(name="Own")
        peer = self.create("bob", name="Peer")
        with patch.object(ConnectedRecords, "item", side_effect=AssertionError("payload read")):
            rows = {row["id"]: row for row in self.page("alice")["entries"]}
        self.assertTrue(rows[own["id"]]["can_delete"])
        self.assertFalse(rows[peer["id"]]["can_delete"])
        self.assertFalse(rows[own["id"]]["can_restore"])
        self.assertFalse(rows[own["id"]]["can_purge"])
        portable = self.request("alice", "items", users_only=True)
        self.assertTrue(all("can_delete" not in row for row in portable["entries"]))

    def test_deleted_action_flags_follow_current_owner_and_admin(self):
        board = self.create()
        self.execute("alice", "delete", self.item_arguments(board))
        for actor in ("alice", "admin", "controller"):
            rows = self.page(actor, trashed=True)["entries"]
            row = next(row for row in rows if row["id"] == board["id"])
            self.assertFalse(row["can_delete"])
            self.assertTrue(row["can_restore"])
            self.assertTrue(row["can_purge"])
        self.assertFalse(self.page("bob", trashed=True)["entries"])

    def test_revocation_before_delivery_rejects_the_permission_projection(self):
        self.create()
        original = ConnectedRecords.page_ownership

        def retire(records, identities):
            result = original(records, identities)
            current = self.roles.read()
            self.roles.change(
                current["revision"],
                lambda value: value["computers"]["alice"].update(approved=False),
                lambda: None,
            )
            return result

        with patch.object(
            ConnectedRecords, "page_ownership", autospec=True, side_effect=retire
        ) as read:
            with self.assertRaises(LibraryError):
                self.page("alice")
            read.assert_called_once()

    def test_permission_opt_in_requires_a_boolean_and_native_presentation(self):
        for value in (1, "true", None):
            with self.assertRaises(LibraryError):
                self.request("alice", "items", presentation=True, include_permissions=value)
        with self.assertRaises(LibraryError):
            self.request("alice", "items", include_permissions=True)
