"""Opt-in policy spans preserve authority, errors and transaction ownership."""

import re
import unittest
from unittest.mock import patch

from custom_components.vestahome import library_read_timing as timing
from custom_components.vestahome.domain.library import LibraryError
from tests.test_connected_library import ConnectedLibraryFixture

LOGGER = "custom_components.vestahome.library_read_timing"


class PolicySubstageTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_disabled_policy_instrumentation_never_reads_the_clock_or_logs(self):
        with (
            patch.object(timing._LOGGER, "isEnabledFor", return_value=False),
            patch.object(timing, "perf_counter", side_effect=AssertionError("Clock")),
            patch.object(timing._LOGGER, "debug", side_effect=AssertionError("Log")),
        ):
            result = self.request("alice", "policy")
        self.assertEqual(result["role"], "User")
        self.assertIsNone(timing._POLICY_TRACE.get())

    def test_enabled_policy_emits_only_closed_stages_and_retains_two_fresh_reads(self):
        with (
            self.assertLogs(LOGGER, "DEBUG") as logs,
            patch.object(self.roles, "read_authority", wraps=self.roles.read_authority) as reads,
        ):
            result = self.request("alice", "policy")
        self.assertEqual(reads.call_count, 2)
        self.assertEqual(result["role"], "User")
        stages = {}
        for line in logs.output:
            match = re.search(
                r"Library policy stage ([a-z_]+): calls (\d+); elapsed [0-9.]+ ms$", line
            )
            if match:
                stages[match[1]] = int(match[2])
        self.assertEqual(set(stages), timing._POLICY_STAGES)
        self.assertEqual(stages["role_store"], 2)
        self.assertTrue(all(count == 1 for stage, count in stages.items() if stage != "role_store"))
        self.assertNotIn("user_alice", str(logs.output))
        self.assertNotIn("token_alice", str(logs.output))
        self.assertIsNone(timing._POLICY_TRACE.get())

    def test_unknown_stage_cannot_echo_private_input(self):
        with (
            patch.object(timing._LOGGER, "isEnabledFor", return_value=True),
            patch.object(timing._LOGGER, "debug") as sink,
            timing.policy_trace(),
            timing.policy_stage("PRIVATE"),
        ):
            pass
        sink.assert_not_called()

    def test_failed_clock_and_log_sink_do_not_replace_success_or_failure(self):
        expected = self.request("alice", "policy")
        with (
            patch.object(timing._LOGGER, "isEnabledFor", return_value=True),
            patch.object(timing, "perf_counter", side_effect=RuntimeError("Clock")),
        ):
            self.assertEqual(
                self.repository.current_policy(
                    self.authority, self.actors["alice"], {"op": "policy"}
                ),
                expected,
            )
        failure = LibraryError("synthetic_failure")
        with (
            patch.object(timing._LOGGER, "isEnabledFor", return_value=True),
            patch.object(timing._LOGGER, "debug", side_effect=RuntimeError("Sink")),
            patch.object(self.repository, "_query", side_effect=failure),
            self.assertRaises(LibraryError) as caught,
        ):
            self.request("alice", "policy")
        self.assertIs(caught.exception, failure)
        self.assertIsNone(timing._POLICY_TRACE.get())

    def test_denied_capture_never_opens_sql_and_clears_trace(self):
        value = self.roles.read()
        self.roles.change(
            value["revision"],
            lambda row: row["computers"]["alice"].update(approved=False),
            lambda: None,
        )
        with (
            self.assertLogs(LOGGER, "DEBUG") as logs,
            patch.object(self.repository.database, "_connect", side_effect=AssertionError("SQL")),
            self.assertRaisesRegex(LibraryError, "connected_unauthorized"),
        ):
            self.request("alice", "policy")
        self.assertNotIn("stage sql_open", str(logs.output))
        self.assertIsNone(timing._POLICY_TRACE.get())

    def test_nested_trace_isolation_and_later_work_has_no_stale_span(self):
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            with timing.policy_trace():
                outer = timing._POLICY_TRACE.get()
                with timing.policy_stage("query"):
                    with timing.policy_trace():
                        self.assertIsNot(outer, timing._POLICY_TRACE.get())
                        with timing.policy_stage("metadata"):
                            pass
                    self.assertIs(outer, timing._POLICY_TRACE.get())
            with patch.object(timing, "perf_counter", side_effect=AssertionError("Leaked")):
                with timing.policy_stage("query"):
                    pass
        self.assertEqual(len(logs.output), 2)
        self.assertIsNone(timing._POLICY_TRACE.get())
