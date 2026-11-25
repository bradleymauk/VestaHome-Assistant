"""Fake native loader/forward lifecycle and clock proof; no HA process or sockets."""

import asyncio
import logging
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from custom_components.vestahome import platform_setup
from tests.test_animation_player import SocketFreeTestLoop


class PlatformSetupTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_forward_awaits_native_imports_then_registration_without_replaying(self):
        events = []

        async def imported(platforms):
            events.append(("imports", platforms))

        async def forwarded(entry, platforms):
            events.append(("forward", platforms))

        platforms = ("binary_sensor", "button")
        integration = SimpleNamespace(
            platforms_are_loaded=lambda _: False, async_get_platforms=imported
        )
        loader = AsyncMock(return_value=integration)
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_forward_entry_setups=forwarded))
        with patch.dict(
            sys.modules, {"homeassistant.loader": SimpleNamespace(async_get_integration=loader)}
        ):
            await platform_setup.forward(hass, SimpleNamespace(domain="vestahome"), platforms)
        self.assertEqual(events, [("imports", platforms), ("forward", platforms)])
        loader.assert_awaited_once()

    async def test_loaded_platforms_are_reused_and_forward_failure_is_unchanged(self):
        original = RuntimeError("synthetic")
        integration = SimpleNamespace(
            platforms_are_loaded=lambda _: True, async_get_platforms=AsyncMock()
        )
        forwarded = AsyncMock(side_effect=original)
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_forward_entry_setups=forwarded))
        with (
            patch.dict(
                sys.modules,
                {
                    "homeassistant.loader": SimpleNamespace(
                        async_get_integration=AsyncMock(return_value=integration)
                    )
                },
            ),
            self.assertRaises(RuntimeError) as caught,
        ):
            await platform_setup.forward(hass, SimpleNamespace(domain="vestahome"), ("button",))
        self.assertIs(caught.exception, original)
        integration.async_get_platforms.assert_not_awaited()
        forwarded.assert_awaited_once()

    async def test_import_cancellation_never_forwards_and_logging_does_not_replace_it(self):
        integration = SimpleNamespace(
            platforms_are_loaded=lambda _: False,
            async_get_platforms=AsyncMock(side_effect=asyncio.CancelledError),
        )
        forwarded = AsyncMock()
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_forward_entry_setups=forwarded))
        with (
            patch.dict(
                sys.modules,
                {
                    "homeassistant.loader": SimpleNamespace(
                        async_get_integration=AsyncMock(return_value=integration)
                    )
                },
            ),
            patch("custom_components.vestahome.setup_timing._LOGGER.log", side_effect=ValueError()),
            self.assertRaises(asyncio.CancelledError),
        ):
            await platform_setup.forward(hass, SimpleNamespace(domain="vestahome"), ("button",))
        forwarded.assert_not_awaited()

    async def test_fixed_stage_clock_and_slow_level(self):
        with (
            patch.object(platform_setup, "perf_counter", side_effect=(1.0, 3.0)),
            patch.object(platform_setup, "process_time", side_effect=(1.0, 1.5)),
            patch.object(platform_setup, "_write") as log,
        ):
            with platform_setup.measure("forward"):
                pass
        self.assertEqual(
            log.call_args.args,
            (
                logging.WARNING,
                "VH-PLATFORM stage=%s elapsed_ms=%.1f scope=%s cached=%s process_cpu_ms=%.1f",
                "forward",
                2000.0,
                "callback",
                None,
                500.0,
            ),
        )
