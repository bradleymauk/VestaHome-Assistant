"""Read-local reuse preserves member authorization, freshness and cleanup."""

import json
import unittest
from unittest.mock import patch

from custom_components.vestahome.connected_library_commands import ConnectedCommands
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.library_records import LibraryRecords
from tests import test_connected_board_batches as batches


class BoardBatchReadTests(unittest.TestCase):
    def setUp(self):
        self.fixture = batches.ConnectedBoardBatchTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def test_normal_reply_preserves_exact_ascii_wire_bytes(self):
        identities = self.fixture.seed_details()
        raw = self.fixture.raw_details(identities)
        result = json.loads(raw)["result"]
        self.assertEqual([entry["id"] for entry in result["entries"]], identities)
        self.assertEqual(result["remaining_ids"], [])
        self.assertEqual(
            raw,
            json.dumps(dict(version=2, result=result), ensure_ascii=True, separators=(",", ":")),
        )

    def test_byte_limited_page_does_not_hydrate_its_suffix(self):
        identities = self.fixture.seed_details(worst=True)
        hydrate = LibraryRecords.item
        reads = []

        def read(records, identity):
            reads.append(identity)
            return hydrate(records, identity)

        with patch.object(LibraryRecords, "item", read):
            first = json.loads(self.fixture.raw_details(identities))["result"]
        count = len(first["entries"])
        self.assertGreater(len(first["remaining_ids"]), 1)
        self.assertEqual(reads, identities[: count + 1])
        self.assertEqual(first["remaining_ids"], identities[count:])

    def test_each_member_still_authorizes_and_scope_is_released_after_success_or_denial(self):
        identities = self.fixture.seed_details()
        query, require = self.fixture.repository._query, ConnectedCommands.require
        decisions, retained, payload_reads = [], [], []
        item = LibraryRecords.item

        def count(context, action, resource):
            decisions.append(action)
            return require(context, action, resource)

        def read_item(records, identity):
            payload_reads.append(identity)
            return item(records, identity)

        def scoped(catalog, access, request):
            if request["op"] != "get_boards":
                return query(catalog, access, request)
            self.assertIsNone(catalog.records._detail_read_cache)
            try:
                return query(catalog, access, request)
            finally:
                retained.append(catalog.records._detail_read_cache)

        with (
            patch.object(self.fixture.repository, "_query", scoped),
            patch.object(ConnectedCommands, "require", count),
            patch.object(LibraryRecords, "item", read_item),
        ):
            self.fixture.raw_details(identities)
            self.assertEqual(decisions, ["View"] * 64)
            foreign = self.fixture.create("bob", "Denied private", True)
            payload_reads.clear()
            with self.assertRaises(LibraryError):
                self.fixture.raw_details(identities[:63] + [foreign["id"]])
            self.assertEqual(payload_reads, [])
        self.assertEqual(retained, [None, None])

    def test_new_transaction_observes_updated_revision_and_privacy(self):
        identities = self.fixture.seed_details()
        before = json.loads(self.fixture.raw_details(identities))["result"]["entries"]
        first = before[0]
        self.fixture.execute(
            "alice",
            "set_privacy",
            dict(identity=first["id"], revision=first["revision"], private=False),
        )
        after = json.loads(self.fixture.raw_details(identities))["result"]["entries"]
        self.assertTrue(first["ownership"]["private"])
        self.assertFalse(after[0]["ownership"]["private"])
        self.assertGreater(int(after[0]["revision"]), int(first["revision"]))
        self.assertEqual(before[1:], after[1:])

    def test_point_presentation_reuses_the_decoded_frame_only_inside_its_transaction(self):
        identity = self.fixture.seed_details()[0]
        decode = LibraryRecords.item
        reads = []

        def count(records, item_id):
            if item_id == identity:
                reads.append(records)
                self.assertIsNotNone(records._detail_read_cache)
            return decode(records, item_id)

        with patch.object(LibraryRecords, "item", count):
            result = self.fixture.request("alice", "get", identity=identity, presentation=True)
        self.assertEqual(result["id"], identity)
        self.assertEqual(len(reads), 1)
        self.assertIsNone(reads[0]._detail_read_cache)
