"""Batch attribution equals scalar presentation after every requested member authorizes."""

import json
import unittest
from unittest.mock import patch

from custom_components.vestahome import connected_board_deletions as deletions
from custom_components.vestahome import connected_board_savers as savers
from custom_components.vestahome.domain.library import LibraryError
from tests import test_connected_board_batches as batches
from tests.test_connected_library import CANDLE, live


class BoardBatchAttributionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = batches.ConnectedBoardBatchTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def mixed_details(self):
        identities = self.fixture.seed_details()

        def profile(value):
            group = value["computers"]["admin"]["group"]
            value["customizations"][group] = dict(
                name="Moderator", accent="#22AA55", preview="Simple"
            )

        self.fixture.roles.change(self.fixture.roles.read()["revision"], profile, live)
        self.fixture.execute("alice", "delete", dict(identity=identities[0], revision="1"))
        self.fixture.execute(
            "admin", "delete", dict(identity=identities[1], revision="1"), confirmed=True
        )
        return [identities[1], CANDLE, identities[0], identities[2]]

    def scalar_details(self, identities):
        return [
            self.fixture.request("alice", "get", identity=identity, presentation=True)
            for identity in identities
        ]

    def test_mixed_attribution_and_order_match_scalar_reads_with_two_bounded_queries(self):
        identities = self.mixed_details()
        expected = self.scalar_details(identities)
        before = self.fixture.repository.database._path.read_bytes()
        with (
            patch.object(savers, "read_many", wraps=savers.read_many) as saver_batch,
            patch.object(deletions, "read_many", wraps=deletions.read_many) as deletion_batch,
            patch.object(savers, "read", side_effect=AssertionError("Scalar saver read in batch")),
            patch.object(
                deletions, "read", side_effect=AssertionError("Scalar deleter read in batch")
            ),
        ):
            result = json.loads(self.fixture.raw_details(identities))["result"]
        self.assertEqual(result["entries"], expected)
        self.assertEqual(result["remaining_ids"], [])
        saver_batch.assert_called_once()
        deletion_batch.assert_called_once()
        rows = result["entries"]
        self.assertEqual(rows[0]["last_saver"]["name"], "Codex")
        self.assertEqual(rows[0]["deleted_by"], dict(name="Moderator", accent="#22AA55"))
        self.assertEqual(rows[2]["deleted_by"], dict(name="Codex", accent="#3B82F6"))
        self.assertNotIn("deleted_by", rows[3])
        self.assertNotIn("last_saver", rows[1])
        self.assertEqual(self.fixture.repository.database._path.read_bytes(), before)

    def test_late_denial_precedes_every_attribution_query(self):
        identities = self.fixture.seed_details()
        foreign = self.fixture.create("bob", "Foreign private", True)
        with (
            patch.object(
                savers, "read_many", side_effect=AssertionError("Saver read before admission")
            ),
            patch.object(
                deletions, "read_many", side_effect=AssertionError("Deleter read before admission")
            ),
            self.assertRaises(LibraryError),
        ):
            self.fixture.raw_details(identities[:63] + [foreign["id"]])

    def test_missing_evidence_is_not_fabricated_and_new_reads_remain_fresh(self):
        identities = self.mixed_details()

        def remove_evidence(catalog):
            catalog.connection.execute(
                "DELETE FROM connected_board_savers WHERE id=?", (identities[0],)
            )
            catalog.connection.execute(
                "DELETE FROM connected_board_deletions WHERE id=?", (identities[2],)
            )

        access = self.fixture.authority.capture(self.fixture.actors["alice"])
        self.fixture.repository._transaction(
            remove_evidence, write=True, before_commit=live, access=access
        )
        expected = self.scalar_details(identities)
        result = json.loads(self.fixture.raw_details(identities))["result"]["entries"]
        self.assertEqual(result, expected)
        self.assertNotIn("last_saver", result[0])
        self.assertEqual(result[0]["deleted_by"]["name"], "Moderator")
        self.assertNotIn("deleted_by", result[2])
        self.assertEqual(result[2]["last_saver"]["name"], "Codex")

    def test_original_only_batch_has_no_attribution_query(self):
        with (
            patch.object(savers, "read_many", wraps=savers.read_many) as saver_batch,
            patch.object(deletions, "read_many", wraps=deletions.read_many) as deletion_batch,
        ):
            result = json.loads(self.fixture.raw_details([CANDLE]))["result"]
        self.assertEqual([row["id"] for row in result["entries"]], [CANDLE])
        for lookup in (saver_batch, deletion_batch):
            self.assertTrue(all(not args[1] for args, _ in lookup.call_args_list))
