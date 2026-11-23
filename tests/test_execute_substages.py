"""Execute diagnostics are closed-label, opt-in and request-local."""

import re
import unittest
from unittest.mock import patch

from custom_components.vestahome import library_read_timing as timing
from tests.test_connected_library import ConnectedLibraryFixture

LOGGER = "custom_components.vestahome.library_read_timing"


class ExecuteSubstageTests(ConnectedLibraryFixture, unittest.TestCase):
    def delete(self):
        board = self.create(name="Synthetic closed-stage board")
        args = dict(identities=[board["id"]], generation=self.generation())
        return board, args, self.prepare("alice", "delete_selected", args)

    def execute_delete(self, args, prepared, generation):
        return self.request(
            "alice",
            "execute",
            command="delete_selected",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
            delta=1,
        )

    def test_disabled_trace_does_not_read_clock_or_emit_messages(self):
        _board, args, (prepared, generation) = self.delete()
        with (
            patch.object(timing._LOGGER, "isEnabledFor", return_value=False),
            patch.object(timing, "perf_counter", side_effect=AssertionError("Clock")),
            patch.object(timing._LOGGER, "debug", side_effect=AssertionError("Log")),
        ):
            result = self.execute_delete(args, prepared, generation)
        self.assertEqual(result["affected"], 1)
        self.assertIsNone(timing._EXECUTE_TRACE.get())

    def test_real_execute_records_closed_costs_and_preserves_receipt(self):
        board, args, (prepared, generation) = self.delete()
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            result = self.execute_delete(args, prepared, generation)
        stages = {}
        for line in logs.output:
            match = re.search(
                r"Library Execute stage ([a-z_]+): calls (\d+); elapsed [0-9.]+ ms$", line
            )
            if match:
                stages[match[1]] = int(match[2])
        self.assertTrue(set(stages) <= timing._EXECUTE_STAGES)
        for stage in (
            "entry_authority",
            "authorization",
            "delta_capture",
            "mutation",
            "receipt_encode",
            "receipt_persist",
            "delta_projection",
            "commit_authority",
            "commit",
            "verification",
        ):
            self.assertEqual(stages[stage], 1)
        for private in (board["id"], board["name"], "user_alice", "token_alice"):
            self.assertNotIn(private, str(logs.output))
        original = self.request("alice", "reconcile", token=prepared["token"])
        self.assertEqual(original, {key: result[key] for key in original})
        self.assertIsNone(timing._EXECUTE_TRACE.get())
        self.assertIsNone(timing._POLICY_TRACE.get())

    def test_nested_traces_and_sink_clock_failure_do_not_leak_context(self):
        with (
            patch.object(timing._LOGGER, "isEnabledFor", return_value=True),
            patch.object(timing._LOGGER, "debug", side_effect=RuntimeError("Sink")),
            patch.object(timing, "perf_counter", side_effect=RuntimeError("Clock")),
        ):
            with timing.execution_trace():
                outer = timing._EXECUTE_TRACE.get()
                with timing.execution_stage("mutation"):
                    with timing.execution_trace():
                        self.assertIsNot(timing._EXECUTE_TRACE.get(), outer)
                        with timing.execution_stage("untrusted-stage"):
                            pass
                self.assertIs(timing._EXECUTE_TRACE.get(), outer)
        self.assertIsNone(timing._EXECUTE_TRACE.get())

    def test_failed_operation_releases_trace_and_remains_rolled_back(self):
        board, args, (prepared, generation) = self.delete()
        with (
            self.assertLogs(LOGGER, "DEBUG"),
            patch.object(self.repository, "_before_commit", side_effect=RuntimeError("Synthetic")),
            self.assertRaises(RuntimeError),
        ):
            self.execute_delete(args, prepared, generation)
        self.assertIsNone(timing._EXECUTE_TRACE.get())
        self.assertFalse(self.request("alice", "get", identity=board["id"])["trashed"])
