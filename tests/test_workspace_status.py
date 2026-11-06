"""Native entry metadata only; no host, device or private configuration."""

import unittest
from types import SimpleNamespace

from custom_components.vestahome.workspace_status import workspace_status


class WorkspaceStatusTests(unittest.TestCase):
    def test_aggregate_health_distinguishes_setup_failure_retry_and_unconfigured(self):
        error = SimpleNamespace(state=SimpleNamespace(value="setup_error"))
        retry = SimpleNamespace(state=SimpleNamespace(value="setup_retry"))
        loaded = SimpleNamespace(state=SimpleNamespace(value="loaded"))
        for entries, expected in (
            ([], "not_configured"),
            ([error], "setup_error"),
            ([retry], "setup_retry"),
            ([error, loaded], "ready"),
        ):
            self.assertEqual(workspace_status(entries, lambda entry: entry is loaded), expected)
