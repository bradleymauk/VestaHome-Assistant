"""Offline checks for content-free diagnostics and storage admission reporting."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from custom_components.vestahome.diagnostics import async_get_config_entry_diagnostics
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from tests.test_animation_player import SocketFreeTestLoop


class NativeDiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_diagnostics_allowlist_excludes_entry_runtime_and_store_details(self):
        private = "synthetic private value"
        entry = SimpleNamespace(
            data={"api_key": private, "origin": private},
            entry_id=private,
            runtime_data=SimpleNamespace(closed=False, last_update_success=True, data=private),
        )
        owner = SimpleNamespace(
            service=SimpleNamespace(state=private),
            error=private,
            history_error=None,
        )
        result = await async_get_config_entry_diagnostics(
            SimpleNamespace(data={DATA_KEY: owner}), entry
        )
        self.assertEqual(
            result,
            {
                "board": {"virtual": False, "loaded": True, "last_update_succeeded": True},
                "library": {
                    "state": "unavailable",
                    "admission_failed": True,
                    "history_admission_failed": False,
                },
            },
        )

    async def test_library_retry_replaces_failure_with_confirmed_admission(self):
        reports = []
        host = LibraryHost(None, None, report_storage_admission=reports.append)
        host.service.async_start = AsyncMock(
            side_effect=[LibraryStorageError("unsupported_library_schema"), None]
        )
        await host.async_start()
        self.assertEqual(host.error, "unsupported_library_schema")
        await host.async_start()
        self.assertIsNone(host.error)
        self.assertEqual(reports, ["unsupported_library_schema", None])
