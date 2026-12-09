"""Fake native loader/forward lifecycle and clock proof; no HA process or sockets."""

import ast
import asyncio
import logging
import sys
import unittest
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from custom_components.vestahome import platform_setup
from tests.test_animation_player import SocketFreeTestLoop


class PlatformSetupTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def setUp(self):
        super().setUp()
        setup = SimpleNamespace(
            SetupPhases=SimpleNamespace(WAIT_IMPORT_PLATFORMS="wait_import_platforms"),
            async_pause_setup=lambda *_args: nullcontext(),
        )
        self.enterContext(patch.dict(sys.modules, {"homeassistant.setup": setup}))

    async def test_boot_preparation_fills_native_cache_before_entry_forwarding(self):
        cached = set()
        integration = SimpleNamespace(
            platforms_are_loaded=cached.issuperset,
            get_platform=cached.add,
            async_get_platforms=AsyncMock(),
        )

        async def executor_job(callback, *args):
            callback(*args)

        hass = SimpleNamespace(
            async_add_executor_job=AsyncMock(side_effect=executor_job),
            config_entries=SimpleNamespace(async_forward_entry_setups=AsyncMock()),
        )
        loader = SimpleNamespace(async_get_integration=AsyncMock(return_value=integration))
        with patch.dict(sys.modules, {"homeassistant.loader": loader}):
            await platform_setup.prepare(hass, "vestahome", platform_setup.BOARD_PLATFORMS)
            await platform_setup.prepare(hass, "vestahome", platform_setup.BOARD_PLATFORMS)
            for platforms in (platform_setup.BOARD_PLATFORMS, platform_setup.PLAYGROUND_PLATFORMS):
                entry = SimpleNamespace(domain="vestahome")
                await platform_setup.forward(hass, entry, platforms)
                hass.config_entries.async_forward_entry_setups.assert_awaited_with(entry, platforms)

        hass.async_add_executor_job.assert_awaited_once()
        integration.async_get_platforms.assert_not_awaited()

    async def test_preparation_import_error_keeps_native_entry_fallback(self):
        integration = SimpleNamespace(
            platforms_are_loaded=lambda _: False, async_get_platforms=AsyncMock()
        )
        hass = SimpleNamespace(
            async_add_executor_job=AsyncMock(side_effect=ImportError()),
            config_entries=SimpleNamespace(async_forward_entry_setups=AsyncMock()),
        )
        loader = SimpleNamespace(async_get_integration=AsyncMock(return_value=integration))
        entry = SimpleNamespace(domain="vestahome")
        platforms = platform_setup.PLAYGROUND_PLATFORMS
        with patch.dict(sys.modules, {"homeassistant.loader": loader}):
            await platform_setup.prepare(hass, entry.domain, platforms)
            await platform_setup.forward(hass, entry, platforms)

        integration.async_get_platforms.assert_awaited_once_with(platforms)
        hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(entry, platforms)

    async def test_native_wait_context_covers_only_uncached_import_and_retires_before_forward(self):
        for cached in (False, True):
            state = SimpleNamespace(events=[], sentinel=object(), active=False, hass=None)

            @contextmanager
            def pause(owner, phase, state=state):
                self.assertIs(owner, state.hass)
                self.assertIs(phase, state.sentinel)
                state.active = True
                state.events.append("pause")
                try:
                    yield
                finally:
                    state.active = False
                    state.events.append("resume")

            async def imported(_platforms, state=state):
                self.assertTrue(state.active)
                state.events.append("import")

            async def forwarded(_entry, _platforms, state=state):
                self.assertFalse(state.active)
                state.events.append("forward")

            integration = SimpleNamespace(
                platforms_are_loaded=lambda _p, cached=cached: cached, async_get_platforms=imported
            )
            hass = SimpleNamespace(
                config_entries=SimpleNamespace(async_forward_entry_setups=forwarded)
            )
            state.hass = hass
            with patch.dict(
                sys.modules,
                {
                    "homeassistant.setup": SimpleNamespace(
                        SetupPhases=SimpleNamespace(WAIT_IMPORT_PLATFORMS=state.sentinel),
                        async_pause_setup=pause,
                    ),
                    "homeassistant.loader": SimpleNamespace(
                        async_get_integration=AsyncMock(return_value=integration)
                    ),
                },
            ):
                await platform_setup.forward(hass, SimpleNamespace(domain="vestahome"), ("sensor",))
            self.assertEqual(
                state.events, ["forward"] if cached else ["pause", "import", "resume", "forward"]
            )

    async def test_native_wait_context_unwinds_original_import_failure_and_cancellation(self):
        for original in (ImportError("synthetic"), asyncio.CancelledError()):
            events = []

            @contextmanager
            def pause(*_args, events=events):
                events.append("pause")
                try:
                    yield
                finally:
                    events.append("resume")

            integration = SimpleNamespace(
                platforms_are_loaded=lambda _p: False,
                async_get_platforms=AsyncMock(side_effect=original),
            )
            forwarded = AsyncMock()
            hass = SimpleNamespace(
                config_entries=SimpleNamespace(async_forward_entry_setups=forwarded)
            )
            with (
                patch.dict(
                    sys.modules,
                    {
                        "homeassistant.setup": SimpleNamespace(
                            SetupPhases=SimpleNamespace(
                                WAIT_IMPORT_PLATFORMS="wait_import_platforms"
                            ),
                            async_pause_setup=pause,
                        ),
                        "homeassistant.loader": SimpleNamespace(
                            async_get_integration=AsyncMock(return_value=integration)
                        ),
                    },
                ),
                self.assertRaises(type(original)) as caught,
            ):
                await platform_setup.forward(hass, SimpleNamespace(domain="vestahome"), ("sensor",))
            self.assertIs(caught.exception, original)
            self.assertEqual(events, ["pause", "resume"])
            forwarded.assert_not_awaited()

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
            patch.object(platform_setup, "thread_time", side_effect=(1.0, 1.125)),
            patch.object(platform_setup, "_write") as log,
        ):
            with platform_setup.measure("forward"):
                pass
        self.assertEqual(
            log.call_args.args,
            (
                logging.WARNING,
                "VH-PLATFORM stage=%s elapsed_ms=%.1f scope=%s cached=%s process_cpu_ms=%.1f thread_cpu_ms=%.1f",
                "forward",
                2000.0,
                "callback",
                None,
                500.0,
                125.0,
            ),
        )

    async def test_module_import_probes_preserve_dependency_failures_and_fixed_names(self):
        root = Path(__file__).parents[1] / "custom_components/vestahome"
        for name in ("binary_sensor", "button", "sensor", "calendar", "native_status", "entity"):
            with self.subTest(name=name):
                tree = ast.parse((root / f"{name}.py").read_text(encoding="utf-8"))
                block = next(node for node in tree.body if isinstance(node, ast.With))
                self.assertEqual(block.items[0].context_expr.args[0].value, f"{name}_import")
                original = ImportError("synthetic dependency")

                def unavailable(*_args, error=original):
                    raise error

                with (
                    patch.object(platform_setup, "_write") as log,
                    self.assertRaises(ImportError) as caught,
                ):
                    exec(
                        compile(
                            ast.Module(body=[block], type_ignores=[]), str(root / name), "exec"
                        ),
                        {
                            "measure": platform_setup.measure,
                            "__builtins__": {"__import__": unavailable},
                        },
                    )
                self.assertIs(caught.exception, original)
                self.assertEqual(log.call_args.args[2], f"{name}_import")

    async def test_import_timing_rejects_dynamic_labels_before_logging(self):
        with patch.object(platform_setup, "_write") as log:
            for stage in ("file/private-path", "sensor_import payload", ""):
                with self.assertRaises(ValueError), platform_setup.measure(stage):
                    pass
            log.assert_not_called()

    async def test_import_boundary_distinguishes_before_body_window_and_tail(self):
        spans = {
            "sensor_import": (4.0, 6.0),
            "calendar_import": (5.0, 7.0),
            "entity_import": (0.0, 1.0),
        }
        with (
            patch.dict(platform_setup._module_spans, spans, clear=True),
            patch.object(platform_setup, "perf_counter", return_value=10.0),
            patch.object(platform_setup, "_write") as log,
        ):
            platform_setup._import_boundary(2.0)
        self.assertEqual(log.call_args.args[2:], (8000.0, 2, 2000.0, 3000.0, 3000.0))

    async def test_import_boundary_reports_shared_inflight_and_missing_bodies_truthfully(self):
        with (
            patch.dict(platform_setup._module_spans, {"sensor_import": (1.0, 6.0)}, clear=True),
            patch.object(platform_setup, "perf_counter", return_value=7.0),
            patch.object(platform_setup, "_write") as log,
        ):
            platform_setup._import_boundary(2.0)
            self.assertEqual(log.call_args.args[2:], (5000.0, 1, -1000.0, 5000.0, 1000.0))
            platform_setup._import_boundary(6.5)
            self.assertEqual(log.call_args.args[2:], (500.0, 0, -1.0, -1.0, -1.0))

    async def test_only_six_fixed_module_stages_can_retain_import_measurements(self):
        with (
            patch.dict(platform_setup._module_spans, {}, clear=True),
            patch.object(platform_setup, "_write"),
        ):
            for stage in platform_setup._IMPORT_STAGES:
                with platform_setup.measure(stage):
                    pass
            with platform_setup.measure("forward"):
                pass
            self.assertEqual(set(platform_setup._module_spans), platform_setup._IMPORT_STAGES)
            self.assertEqual(len(platform_setup._module_spans), 6)
