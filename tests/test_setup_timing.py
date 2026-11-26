"""Virtual-clock setup timing and lifecycle proof; no HA host or real waits."""

import asyncio
import logging
import unittest
from unittest.mock import patch

from custom_components.vestahome import setup_diagnostics, setup_timing
from tests.test_animation_player import SocketFreeTestLoop


class SetupTimingTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_slow_watchdog_attributes_stage_and_loop_delay_and_is_cancelled(self):
        now = 0.0
        with patch.object(setup_timing._LOGGER, "log") as log:
            timing = setup_timing.SetupTiming("integration", clock=lambda: now)
            now = 2.0
            timing.move("library")
            now = 12.0
            timing._warn()
            self.assertEqual(log.call_args.args[-3:], ("library", 10000.0, 2000.0))
            now = 13.0
            timing.move("computers")
            now = 14.0
            timing.finish("returned")
        self.assertTrue(timing.timer.cancelled())
        self.assertEqual(log.call_args.args[0], logging.WARNING)
        self.assertEqual(
            log.call_args.args[2:],
            ("integration", "returned", 14000.0, "library", 11000.0, 2000.0, "unavailable"),
        )

    async def test_fast_setup_stays_debug_only_and_retains_no_timer(self):
        with patch.object(setup_timing._LOGGER, "log") as log:
            timing = setup_timing.SetupTiming("entry", clock=lambda: 0.0)
            timing.move("device")
            timing.finish("returned")
        self.assertTrue(timing.timer.cancelled())
        self.assertTrue(all(call.args[0] == logging.DEBUG for call in log.call_args_list))

    async def test_timing_logging_failure_cannot_replace_original_setup_failure(self):
        original = RuntimeError("synthetic failure")

        @setup_diagnostics.diagnose_setup("entry")
        async def setup():
            setup_diagnostics.setup_stage("configuration")
            raise original

        with (
            patch.object(setup_timing._LOGGER, "log", side_effect=ValueError()),
            patch.object(setup_diagnostics._LOGGER, "warning"),
            self.assertRaises(RuntimeError) as caught,
        ):
            await setup()
        self.assertIs(caught.exception, original)
        self.assertIsNone(setup_diagnostics._CURRENT.get())

    async def test_cancelled_setup_finishes_observer_without_replaying_action(self):
        calls = 0

        @setup_diagnostics.diagnose_setup("entry")
        async def setup():
            nonlocal calls
            calls += 1
            raise asyncio.CancelledError

        with (
            patch.object(setup_timing._LOGGER, "log") as log,
            self.assertRaises(asyncio.CancelledError),
        ):
            await setup()
        self.assertEqual(calls, 1)
        self.assertEqual(log.call_args.args[2:4], ("entry", "cancelled"))
        self.assertIsNone(setup_diagnostics._CURRENT.get())
