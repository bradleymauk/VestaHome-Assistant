"""Deterministic read timing and privacy; no files, credentials or live service."""

import json
import unittest
from unittest.mock import patch

from custom_components.vestahome.library_read_timing import (
    encode,
    execute,
    execution_stage,
    log_browser_bulk_timing,
    query,
    scheduled_read,
)
from tests.test_animation_player import SocketFreeTestLoop

LOGGER = "custom_components.vestahome.library_read_timing"


class LibraryReadTimingTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def test_browser_bulk_summary_logs_only_bounded_aggregate_fields(self):
        sample = dict(
            v=1,
            client="HA",
            product="Note",
            side="writer",
            withDelta=43,
            kind="boards",
            requested=70,
            verified=70,
            outcome="settled",
            firstReceiptMs=110,
            lastReceiptMs=5600,
            settledMs=5700,
            countPaintMs=5731.5,
        )
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            self.assertTrue(log_browser_bulk_timing(sample))
        self.assertIn('"verified": 70', logs.output[0])
        self.assertIn('"countPaintMs": 5731.5', logs.output[0])
        with self.assertNoLogs(LOGGER, "DEBUG"):
            for changes in (
                {"board": "PRIVATE"},
                {"product": "PRIVATE"},
                {"side": "peer"},
                {"client": "WPF"},
                {"v": True},
                {"withDelta": True},
                {"withDelta": 71},
                {"verified": 69},
                {"settledMs": float("nan")},
                {"countPaintMs": 5000},
                {"firstReceiptMs": True},
            ):
                self.assertFalse(log_browser_bulk_timing({**sample, **changes}))

    async def test_worker_timings_preserve_admission_and_redact_payload(self):
        for command in ("rename", "move", "move_original", "rotation_move", "rotation_rename"):
            for op in ("prepare", "execute", "direct"):
                with self.subTest(command=command, op=op):
                    await self._check_worker_timing(command, op)

    async def _check_worker_timing(self, command, op):
        ready = object()
        result = object()

        async def schedule(work, *, read, ready, expected=ready):
            self.assertFalse(read)
            self.assertIs(ready, expected)
            return work()

        with self.assertLogs(LOGGER, "DEBUG") as logs:
            actual = await scheduled_read(
                schedule,
                lambda result=result: result,
                dict(op=op, command=command, arguments="PRIVATE"),
                read=False,
                ready=ready,
            )
        self.assertIs(actual, result)
        operation = command.replace("_", " ")
        if not command.startswith("rotation_"):
            operation = "board " + command.removesuffix("_original")
        self.assertIn(
            f"Library {operation} {'preparation' if op == 'prepare' else 'execution'}",
            logs.output[0],
        )
        self.assertIn("queue", logs.output[0])
        self.assertIn("worker", logs.output[0])
        self.assertIn("return_to_loop", logs.output[1])
        self.assertNotIn("PRIVATE", str(logs.output))

    def test_metadata_stage_labels_and_clock_failure_preserve_one_write(self):
        result = object()

        class Repository:
            calls = 0

            def execute(self, authority, actor, **request):
                with execution_stage("mutation"):
                    self.calls += 1
                    return result

        def submit(command):
            return execute(
                repository,
                None,
                None,
                {"command": command, "arguments": "PRIVATE"},
                before_commit=None,
                include_category_delta=True,
            )

        for command in ("move", "rename", "rotation_move", "rotation_rename"):
            repository = Repository()
            with self.assertLogs(LOGGER, "DEBUG") as logs:
                self.assertIs(submit(command), result)
            self.assertIn("Library Execute stage mutation: calls 1", logs.output[0])
            self.assertNotIn("PRIVATE", str(logs.output))
            self.assertEqual(repository.calls, 1)
        repository = Repository()
        with (
            patch(f"{LOGGER}._LOGGER.isEnabledFor", return_value=True),
            patch(f"{LOGGER}.perf_counter", side_effect=RuntimeError("clock unavailable")),
        ):
            self.assertIs(submit("move"), result)
            self.assertEqual(repository.calls, 1)
            self.assertEqual(encode("direct", {}), '{"version":2,"result":{}}')

    def test_bulk_timing_sink_failure_cannot_replace_result_or_original_failure(self):
        result = object()

        class Repository:
            def execute(self, authority, actor, **request):
                return result

        with (
            patch(f"{LOGGER}._LOGGER.isEnabledFor", return_value=True),
            patch(f"{LOGGER}._LOGGER.debug", side_effect=RuntimeError("sink failed")),
        ):
            for command in (
                "delete_selected",
                "restore_selected",
                "purge_selected",
                "rotation_delete_selected",
                "rotation_restore_selected",
                "rotation_purge_selected",
                "rotation_move",
            ):
                self.assertIs(
                    execute(
                        Repository(),
                        None,
                        None,
                        {"command": command},
                        before_commit=None,
                        include_category_delta=True,
                    ),
                    result,
                )
            failure = ValueError("private original")
            with patch.object(Repository, "execute", side_effect=failure):
                with self.assertRaises(ValueError) as caught:
                    execute(
                        Repository(),
                        None,
                        None,
                        {"command": "delete_selected"},
                        before_commit=None,
                        include_category_delta=True,
                    )
            self.assertIs(caught.exception, failure)

    async def test_bulk_worker_timings_use_closed_labels_only(self):
        async def schedule(work, **options):
            return work()

        with self.assertLogs(LOGGER, "DEBUG") as logs:
            value = await scheduled_read(
                schedule,
                lambda: "unchanged",
                dict(op="execute", command="rotation_restore_selected", arguments="PRIVATE"),
                read=False,
                ready=None,
            )
        self.assertEqual(value, "unchanged")
        self.assertIn("Library rotation batch restore execution", logs.output[0])
        self.assertIn("return_to_loop", logs.output[1])
        self.assertNotIn("PRIVATE", str(logs.output))

    async def test_delete_worker_return_delay_is_separate_from_sql_work(self):
        result = object()

        async def schedule(work, **_options):
            return work()

        with (
            self.assertLogs(LOGGER, "DEBUG") as logs,
            patch(f"{LOGGER}.perf_counter", side_effect=[1, 1.1, 1.3, 1.5]),
        ):
            actual = await scheduled_read(
                schedule,
                lambda: result,
                dict(op="execute", command="delete"),
                read=False,
                ready=None,
            )
        self.assertIs(actual, result)
        self.assertIn("worker 200.0 ms", logs.output[0])
        self.assertIn("return_to_loop 200.0 ms", logs.output[1])

    async def test_delete_reservation_and_execution_are_timed_without_logging_arguments(self):
        for op in ("prepare", "execute"):
            result = object()

            async def schedule(work, *, read, ready):
                self.assertFalse(read)
                return work()

            with self.assertLogs(LOGGER, "DEBUG") as logs:
                actual = await scheduled_read(
                    schedule,
                    lambda result=result: result,
                    dict(op=op, command="delete", arguments="PRIVATE"),
                    read=False,
                    ready=None,
                )
            self.assertIs(actual, result)
            self.assertIn("queue", logs.output[0])
            self.assertNotIn("PRIVATE", str(logs.output))

    def test_delete_execution_clock_keeps_receipt_and_wire_unchanged(self):
        result = object()

        class Repository:
            def execute(self, authority, actor, **request):
                return result

        with self.assertLogs(LOGGER, "DEBUG") as logs:
            actual = execute(
                Repository(),
                object(),
                object(),
                {"command": "delete"},
                before_commit=lambda: None,
                include_category_delta=True,
            )
            wire = encode("execute", {"safe": True})
        self.assertIs(actual, result)
        self.assertEqual(wire, '{"version":2,"result":{"safe":true}}')
        self.assertIn("commit_and_delta", logs.output[0])

    def test_metadata_continuations_are_scheduled_as_reads_not_writes(self):
        from custom_components.vestahome.connected_library_host import read_only_request

        for op in ("metadata_capabilities", "metadata_get", "metadata_items", "metadata_tags"):
            self.assertTrue(read_only_request(dict(op=op)))
        self.assertFalse(read_only_request(dict(op="metadata_update")))

    async def test_queue_and_worker_time_preserve_admission_and_result(self):
        events = []
        result = object()

        def ready():
            events.append("admitted")

        def call():
            events.append("worker")
            return result

        async def schedule(work, *, read, ready):
            self.assertTrue(read)
            ready()
            return work()

        with (
            self.assertLogs(LOGGER, "DEBUG") as logs,
            patch(f"{LOGGER}.perf_counter", side_effect=[1, 1.2, 1.23]),
        ):
            actual = await scheduled_read(
                schedule, call, dict(op="library_metadata"), read=True, ready=ready
            )
        self.assertIs(actual, result)
        self.assertEqual(events, ["admitted", "worker"])
        self.assertIn("queue 200.0 ms; worker 30.0 ms", logs.output[0])

    async def test_disabled_and_unrecognized_requests_do_not_wrap_work_or_read_clock(self):
        call, ready = object(), object()

        async def schedule(work, **options):
            self.assertIs(work, call)
            self.assertEqual(options, dict(read=True, ready=ready))
            return "unchanged"

        for enabled, payload in (
            (False, dict(op="policy")),
            (True, dict(op="private-name")),
            (True, dict(op=[])),
            (True, None),
        ):
            with (
                patch(f"{LOGGER}._LOGGER.isEnabledFor", return_value=enabled),
                patch(f"{LOGGER}.perf_counter", side_effect=AssertionError("Clock used")),
            ):
                self.assertEqual(
                    await scheduled_read(schedule, call, payload, read=True, ready=ready),
                    "unchanged",
                )

    async def test_cancellation_and_admission_failure_propagate_without_worker(self):
        import asyncio

        for error in (asyncio.CancelledError(), ValueError("private-error")):

            async def schedule(work, _error=error, **options):
                raise _error

            with self.assertRaises(type(error)), self.assertNoLogs(LOGGER, "DEBUG"):
                await scheduled_read(
                    schedule,
                    lambda: self.fail("Worker ran"),
                    dict(op="policy"),
                    read=True,
                    ready=None,
                )

    async def test_authorized_query_and_encoding_keep_exact_wire_bytes_and_hide_content(self):
        class Repository:
            def query(self, access, request):
                self.access, self.request = access, request
                return {"name": "private-name", "text": "private-content"}

        repository, access = Repository(), object()
        request = dict(op="get", identity="private-id")
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            result = query(repository, access, request)
            response = encode("get", result)
        self.assertIs(repository.access, access)
        self.assertIs(repository.request, request)
        self.assertEqual(
            response,
            json.dumps(dict(version=2, result=result), ensure_ascii=True, separators=(",", ":")),
        )
        self.assertIn("query", logs.output[0])
        self.assertIn("encoding", logs.output[1])
        self.assertNotIn("private", " ".join(logs.output))
