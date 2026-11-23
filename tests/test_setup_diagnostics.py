"""Actual setup boundary over memory ports; no HA host, devices or credentials."""

import asyncio
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from custom_components.vestahome import async_setup_entry
from custom_components.vestahome import setup_diagnostics as diagnostics
from custom_components.vestahome.library_database import LibraryStorageError
from tests.test_animation_player import SocketFreeTestLoop


class NotReady(Exception):
    pass


class Poison(Exception):
    def __str__(self):
        raise AssertionError("Private exception formatting was accessed.")

    def __repr__(self):
        raise AssertionError("Private exception representation was accessed.")


class SetupDiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def setUp(self):
        diagnostics._RECENT.clear()
        self.log = self.enterContext(patch.object(diagnostics._LOGGER, "warning"))
        self.enterContext(patch.object(diagnostics.time, "monotonic", return_value=10.0))

    async def test_actual_entry_busy_attribution_uses_ha_retry_without_dispatch_or_runtime_setup(
        self,
    ):
        project = AsyncMock(side_effect=LibraryStorageError("library_busy"))
        modules = {
            "homeassistant.const": SimpleNamespace(CONF_API_KEY="api_key"),
            "homeassistant.exceptions": SimpleNamespace(
                ConfigEntryError=ValueError, ConfigEntryNotReady=NotReady
            ),
            "custom_components.vestahome.coordinator": SimpleNamespace(
                BoardCoordinator=AsyncMock()
            ),
            "custom_components.vestahome.entity": SimpleNamespace(PLATFORMS=[]),
            "custom_components.vestahome.native_attribution": SimpleNamespace(project=project),
        }
        with patch.dict(sys.modules, modules), self.assertRaises(NotReady) as failure:
            await async_setup_entry(SimpleNamespace(), SimpleNamespace(options={}))
        project.assert_awaited_once()
        modules["custom_components.vestahome.coordinator"].BoardCoordinator.assert_not_called()
        self.assertIn("Reference:", str(failure.exception))
        self.assertEqual(
            self.log.call_args.args[1:5],
            ("entry", "attribution", "library_busy", "LibraryStorageError"),
        )

    async def test_unknown_failure_retains_original_and_never_formats_private_payload(self):
        failure = Poison()

        @diagnostics.diagnose_setup("entry")
        async def setup():
            diagnostics.setup_stage("platforms")
            raise failure

        with self.assertRaises(Poison) as caught:
            await setup()
        self.assertIs(caught.exception, failure)
        self.assertEqual(
            self.log.call_args.args[1:5], ("entry", "platforms", "unexpected", "Exception")
        )
        self.assertNotIn("exc_info", self.log.call_args.kwargs)
        self.assertIsNone(diagnostics._CURRENT.get())

    async def test_cancelled_setup_is_quiet_and_releases_its_context(self):
        @diagnostics.diagnose_setup("entry")
        async def setup():
            diagnostics.setup_stage("board_first_read")
            raise asyncio.CancelledError

        with self.assertRaises(asyncio.CancelledError):
            await setup()
        self.log.assert_not_called()
        self.assertFalse(diagnostics._RECENT)
        self.assertIsNone(diagnostics._CURRENT.get())

    async def test_wrapped_first_read_reports_fixed_cause_without_private_details(self):
        @diagnostics.diagnose_setup("entry")
        async def setup():
            diagnostics.setup_stage("playground_first_read")
            raise Poison() from LibraryStorageError("library_unavailable")

        with self.assertRaises(Poison):
            await setup()
        self.assertEqual(
            self.log.call_args.args[1:5],
            ("entry", "playground_first_read", "library_unavailable", "Exception"),
        )

    async def test_logger_failure_cannot_replace_original_setup_failure(self):
        self.log.side_effect = Poison()
        failure = ValueError("PRIVATE CONFIGURATION")

        @diagnostics.diagnose_setup("integration")
        async def setup():
            raise failure

        with self.assertRaises(ValueError) as caught:
            await setup()
        self.assertIs(caught.exception, failure)
        self.assertEqual(self.log.call_count, 1)

    async def test_private_storage_code_and_degraded_participant_are_redacted(self):
        @diagnostics.diagnose_setup("integration")
        async def setup():
            diagnostics.setup_stage("computers")
            diagnostics.report_setup_issue(LibraryStorageError(Poison()))
            return True

        self.assertTrue(await setup())
        self.assertEqual(
            self.log.call_args.args[1:5],
            ("integration", "computers", "library_storage", "LibraryStorageError"),
        )

    async def test_repeated_failures_share_reference_count_and_log_rate_limit(self):
        @diagnostics.diagnose_setup("entry")
        async def setup():
            raise Poison()

        for _ in range(100):
            with self.assertRaises(Poison):
                await setup()
        self.assertEqual(self.log.call_count, 1)
        first = self.log.call_args.args[5]
        self.assertEqual(next(iter(diagnostics._RECENT.values()))[2], 100)
        with (
            patch.object(diagnostics.time, "monotonic", return_value=71.0),
            self.assertRaises(Poison),
        ):
            await setup()
        self.assertEqual(self.log.call_args.args[5:], (first, 101))

    async def test_busy_outside_attribution_and_storage_faults_are_not_retried(self):
        for stage, code in (("platforms", "library_busy"), ("attribution", "library_unavailable")):
            failure = LibraryStorageError(code)

            @diagnostics.diagnose_setup("entry")
            async def setup(stage=stage, failure=failure):
                diagnostics.setup_stage(stage)
                raise failure

            with self.assertRaises(LibraryStorageError) as caught:
                await setup()
            self.assertIs(caught.exception, failure)

    async def test_setup_stage_context_is_independent_between_concurrent_entries(self):
        entered, release = asyncio.Event(), asyncio.Event()

        @diagnostics.diagnose_setup("entry")
        async def slow():
            diagnostics.setup_stage("attribution")
            entered.set()
            await release.wait()
            raise Poison()

        @diagnostics.diagnose_setup("entry")
        async def fast():
            diagnostics.setup_stage("device")
            raise Poison()

        task = asyncio.create_task(slow())
        try:
            await entered.wait()
            with self.assertRaises(Poison):
                await fast()
        finally:
            release.set()
            with self.assertRaises(Poison):
                await task
        self.assertEqual(
            [call.args[2] for call in self.log.call_args_list], ["device", "attribution"]
        )

    def test_incident_cache_is_bounded_and_retains_no_exception_objects(self):
        for stage in diagnostics._STAGES:
            for reason in ("unexpected", "library_busy", "timeout"):
                diagnostics._report(diagnostics._Attempt("entry", stage), reason, "Exception")
        self.assertEqual(len(diagnostics._RECENT), 32)
        self.assertTrue(
            all(
                isinstance(value[0], str) and len(value[0]) == 32
                for value in diagnostics._RECENT.values()
            )
        )
