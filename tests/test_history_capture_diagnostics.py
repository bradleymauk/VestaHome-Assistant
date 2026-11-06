"""Publication failure provenance never includes exception text or private inputs."""

import asyncio
import unittest
from collections import OrderedDict
from unittest.mock import patch

from custom_components.vestahome import history_capture
from custom_components.vestahome.domain.history import HistoryError


class HistoryCaptureDiagnosticsTests(unittest.TestCase):
    def test_fixed_stage_reason_and_family_are_rate_limited_without_private_text(self):
        with (
            patch.object(history_capture, "_RECENT", OrderedDict()),
            patch.object(history_capture.time, "monotonic", return_value=100),
            patch.object(history_capture._LOGGER, "warning") as log,
        ):
            history_capture.capture_failure("prepare", HistoryError("history_not_admitted"))
            history_capture.capture_failure("prepare", HistoryError("history_not_admitted"))
            self.assertEqual(log.call_count, 1)
            self.assertEqual(
                log.call_args.args[1:], ("prepare", "history_not_admitted", "HistoryError")
            )
            history_capture.capture_failure("private-stage", HistoryError("private-code"))
            rendered = log.call_args.args[0] % log.call_args.args[1:]
            self.assertNotIn("private", rendered)
            self.assertIn("reason=unexpected", rendered)
            history_capture.capture_failure("metadata", asyncio.CancelledError())
            self.assertEqual(log.call_count, 2)

    def test_logging_failure_cannot_replace_capture_failure_and_cache_is_bounded(self):
        with (
            patch.object(history_capture, "_RECENT", OrderedDict()),
            patch.object(history_capture._LOGGER, "warning", side_effect=RuntimeError("private")),
        ):
            for stage in ("prepare", "metadata", "virtual_commit", "physical_capture"):
                for reason in history_capture._REASONS:
                    history_capture.capture_failure(stage, HistoryError(reason))
            self.assertEqual(len(history_capture._RECENT), 32)
