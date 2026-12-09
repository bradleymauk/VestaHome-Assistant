"""Native-only occurrence projection; synthetic SQLite and authority records."""

import unittest
from unittest.mock import patch

from custom_components.vestahome import connected_board_savers
from custom_components.vestahome.domain.library import LibraryError
from tests import test_connected_rotations as rotation_fixture
from tests.test_connected_library import ConnectedLibraryFixture


class RotationOccurrencePresentationTests(ConnectedLibraryFixture, unittest.TestCase):
    query = rotation_fixture.ConnectedRotationTests.query
    save = rotation_fixture.ConnectedRotationTests.save
    definition = rotation_fixture.ConnectedRotationTests.definition

    def test_bundled_sources_have_no_fabricated_saver(self):
        original = self.request(
            "alice", "get", identity="b34fa6e0-4d76-4fcb-9f82-51dad74b0002", presentation=True
        )
        saved = self.save("alice", original)
        value = self.query("alice", "rotation_get", identity=saved["id"], presentation=True)
        self.assertTrue(
            all("last_saver" not in row and not row["private"] for row in value["occurrences"])
        )

    def test_inaccessible_source_metadata_is_not_exposed_by_a_visible_rotation(self):
        board = self.create("bob")
        saved = self.save("alice", board)
        self.execute("bob", "set_privacy", self.item_arguments(board) | {"private": True})
        hidden = self.query("alice", "rotation_get", identity=saved["id"], presentation=True)
        self.assertTrue(
            all("last_saver" not in row and not row["private"] for row in hidden["occurrences"])
        )
        self.assertTrue(all("source_name" not in row for row in hidden["occurrences"]))
        own = self.query("bob", "rotation_get", identity=saved["id"], presentation=True)
        self.assertTrue(all(row["private"] for row in own["occurrences"]))

    def test_authority_turnover_before_delivery_rejects_occurrence_projection(self):
        board = self.create()
        saved = self.save("alice", board)

        def retire(*args):
            savers = connected_board_savers.read_many(*args)
            current = self.roles.read()
            self.roles.change(
                current["revision"],
                lambda value: value["computers"]["alice"].update(approved=False),
                lambda: None,
            )
            return savers

        with patch(
            "custom_components.vestahome.rotation_occurrences.read_many", side_effect=retire
        ):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.query("alice", "rotation_get", identity=saved["id"], presentation=True)

    def test_native_occurrences_use_board_saver_and_leave_portable_response_unchanged(self):
        board = self.create("bob")
        saved = self.save("alice", board, board)
        profiles = self.roles.read()

        def customize(value):
            for client, name, accent in (
                ("alice", "Rotation owner", "#FF8800"),
                ("bob", "Codex", "#3B82F6"),
            ):
                value.setdefault("customizations", {})[value["computers"][client]["group"]] = dict(
                    name=name, accent=accent, preview="Realistic"
                )

        self.roles.change(profiles["revision"], customize, lambda: None)
        self.assertNotIn("occurrences", self.query("alice", "rotation_get", identity=saved["id"]))
        result = self.query("alice", "rotation_get", identity=saved["id"], presentation=True)
        self.assertEqual(len(result["occurrences"]), 2)
        for entry, occurrence in zip(
            result["definition"]["entries"], result["occurrences"], strict=True
        ):
            self.assertEqual((occurrence["id"], occurrence["board"]), (entry["id"], board["id"]))
            self.assertFalse(occurrence["private"])
            self.assertTrue(occurrence["synced"])
            self.assertEqual(occurrence["source_name"], board["name"])
            self.assertEqual(occurrence["last_saver"]["name"], "Codex")
            self.assertEqual(occurrence["last_saver"]["accent"], "#3B82F6")
            self.assertNotIn("_last_saver", occurrence)

    def test_batch_reuses_authorized_source_lookup_and_keeps_generation_and_privacy_checks(self):
        board = self.create(private=True)
        rotations = [
            self.save("alice", board, board, name=f"Private {index}") for index in range(20)
        ]
        generation = self.generation()
        with patch(
            "custom_components.vestahome.rotation_occurrences.read_many",
            wraps=connected_board_savers.read_many,
        ) as reads:
            result = self.query(
                "alice",
                "rotation_get_batch",
                identities=[row["id"] for row in rotations],
                generation=generation,
                presentation=True,
            )
        self.assertEqual(reads.call_count, 1)
        self.assertEqual(len(result["entries"]), 20)
        self.assertTrue(
            all(item["private"] for row in result["entries"] for item in row["occurrences"])
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.query("bob", "rotation_get", identity=rotations[0]["id"], presentation=True)
        for invalid in (1, "true", None):
            with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
                self.query(
                    "alice", "rotation_get", identity=rotations[0]["id"], presentation=invalid
                )
