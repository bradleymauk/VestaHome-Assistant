"""Repeatable development probes use real isolated stores and bounded scheduling."""

import math
import unittest
from contextlib import closing
from unittest.mock import patch

from tests.test_animation_player import SocketFreeTestLoop
from tools.delete_latency_probe import Fixture, profile_size
from tools.delete_queue_probe import scenario


class DeleteProfileTests(unittest.TestCase):
    def test_invalid_sizes_cannot_allocate_or_open_any_store(self):
        with patch(
            "tools.delete_latency_probe.tempfile.TemporaryDirectory", side_effect=AssertionError
        ):
            for count in (0, 31, 2501, True, "100"):
                with self.assertRaises(ValueError):
                    Fixture(count)

    def test_owned_fixture_has_valid_public_private_boards_rotations_and_cleanup(self):
        fixture = Fixture(32)
        directory = fixture.directory
        try:
            with closing(fixture.repository.database._connect(readonly=True)) as connection:
                self.assertEqual(
                    connection.execute(
                        "SELECT count(*),sum(private) FROM item_ownership"
                    ).fetchone(),
                    (32, 16),
                )
                self.assertEqual(
                    connection.execute("SELECT count(*),sum(private) FROM rotations").fetchone(),
                    (16, 8),
                )
            fixture.repository.validate_startup()
        finally:
            fixture.close()
        self.assertFalse(directory.exists())

    def test_profile_verifies_real_receipts_deltas_originals_and_finite_stages(self):
        report = profile_size(32, 1)
        self.assertEqual((report["boards"], report["rotations"]), (32, 16))
        for phase in ("prepare", "execute"):
            self.assertTrue(math.isfinite(report["uninstrumented_ms"][phase]["mean"]))
            self.assertGreater(report["profiled"][phase + ".sql.commit"]["calls"], 0)
            self.assertGreater(report["profiled"][phase + ".role.read"]["calls"], 0)
        self.assertGreater(report["profiled"]["execute.receipt.lookup"]["calls"], 0)
        self.assertGreater(report["profiled"]["execute.delta.project"]["calls"], 0)
        self.assertGreater(report["profiled"]["prepare.receipt.reserve"]["calls"], 0)


class DeleteQueueProbeTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_admitted_readers_drain_then_writer_precedes_all_late_reads(self):
        report = await scenario(0)
        self.assertEqual(
            report["start_order"][:5],
            [*(f"earlier-{index}" for index in range(4)), "delete-prepare"],
        )
        self.assertTrue(report["recovered_original"])

    async def test_queued_revocation_rejects_write_before_reserving_a_receipt(self):
        report = await scenario(0, revoke=True)
        self.assertFalse(report["recovered_original"])

    async def test_cancelled_queued_background_read_never_starts(self):
        report = await scenario(0, cancel_late=True)
        self.assertNotIn("late-4", report["start_order"])
        self.assertTrue(report["recovered_original"])
