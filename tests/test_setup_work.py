"""Synthetic startup-job clocks and scheduler ownership; no HA, files or sockets."""

import logging
import unittest
from unittest.mock import patch

from custom_components.vestahome import setup_diagnostics, setup_work
from custom_components.vestahome.library_service import LibraryService
from custom_components.vestahome.setup_timing import SetupTiming
from tests.test_animation_player import SocketFreeTestLoop


class SetupWorkTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_final_setup_row_retains_slowest_completed_job_and_inclusive_sections(self):
        now = 0.0
        timing = SetupTiming("integration", clock=lambda: now)
        try:
            timing.record_work(
                "library_start",
                (100.0, 200.0, 3000.0, 400.0),
                {"base": 2500.0, "item_rows": 2000.0, "private-label": 99.0},
                1850.0,
            )
            expected = timing.work_summary
            timing.record_work("library_history", (1.0, 2.0, 3.0, 4.0), {}, 2.0)
            self.assertEqual(timing.work_summary, expected)
            self.assertEqual(timing.work_total_ms, 3700.0)
            self.assertIn("work_ms=3000.0", expected)
            self.assertIn("thread_cpu_ms=1850.0", expected)
            self.assertIn("base_ms=2500.0,item_rows_ms=2000.0", expected)
            self.assertIn("rotations_ms=-1.0", expected)
            self.assertNotIn("private-label", expected)
            now = 15.0
            with patch("custom_components.vestahome.setup_timing._LOGGER.log") as log:
                timing.finish("returned")
            self.assertEqual(log.call_args.args[-1], expected)
            self.assertLess(len(expected), 400)
            timing.record_work("library_history", (10000.0, 0.0, 0.0, 0.0), {}, 0.0)
            self.assertEqual(timing.work_summary, expected)
        finally:
            timing.timer.cancel()

    async def test_owned_worker_reports_once_after_settlement_and_not_before(self):
        report = []
        cpu = iter((10.0, 10.25))
        job = setup_work.SetupWork(
            lambda: None,
            "integration",
            "library_start",
            cpu_clock=lambda: next(cpu),
            report=lambda *args: report.append(args),
        )
        job.dispatch()
        job.returned()
        self.assertEqual(report, [])
        job()
        job.returned()
        job.returned()
        self.assertEqual(len(report), 1)
        self.assertIsNone(job.report)
        self.assertEqual(report[0][0], "library_start")
        self.assertEqual(len(report[0][1]), 4)
        self.assertEqual(report[0][3], 250.0)

    async def test_summary_failure_cannot_replace_actual_worker_value_or_failure(self):
        async def executor(call):
            return call()

        service = LibraryService(object(), executor)
        result = object()
        for failure in (False, True):
            original = ValueError("synthetic")

            def call(failure=failure, original=original):
                if failure:
                    raise original
                return result

            def broken(*_args):
                raise RuntimeError("synthetic diagnostic failure")

            job = setup_work.SetupWork(call, "integration", "library_start", report=broken)
            if failure:
                with self.assertRaises(ValueError) as caught:
                    job()
                self.assertIs(caught.exception, original)
                job.dispatch()
                job.returned()
            else:
                outcome = await service._perform(job)
                self.assertIs(outcome.value, result)
                self.assertIsNone(outcome.failure)
            self.assertIsNone(job.report)

    async def test_clocks_separate_queue_executor_work_and_loop_return(self):
        now = 0.0
        result = object()

        def call():
            nonlocal now
            now = 5.0
            return result

        cpu = iter((10.0, 10.25))
        job = setup_work.SetupWork(
            call, "integration", "library_start", clock=lambda: now, cpu_clock=lambda: next(cpu)
        )
        now = 1.0
        job.dispatch()
        now = 3.0
        self.assertIs(job(), result)
        now = 9.0
        with patch.object(setup_work, "_write") as log:
            job.returned()
        self.assertEqual(log.call_args.args[0], logging.WARNING)
        self.assertIn("thread_cpu_ms=%.1f", log.call_args.args[1])
        self.assertEqual(
            log.call_args.args[2:],
            ("integration", "library_start", 1000.0, 2000.0, 2000.0, 4000.0, 9000.0, 250.0),
        )

    async def test_original_failure_is_preserved_and_unfinished_work_is_not_completed(self):
        original = ValueError("synthetic")

        def call():
            raise original

        job = setup_work.SetupWork(call, "entry", "attribution")
        with patch.object(setup_work, "_write") as log:
            job.dispatch()
            job.returned()
            log.assert_not_called()
            with self.assertRaises(ValueError) as caught:
                job()
            job.returned()
        self.assertIs(caught.exception, original)
        self.assertEqual(log.call_args.args[0], logging.DEBUG)

    async def test_submitting_context_is_captured_and_observer_is_bounded_and_retires(self):
        def call():
            return None

        self.assertIs(setup_diagnostics.setup_work(call), call)
        timing = SetupTiming("integration")
        token = setup_diagnostics._CURRENT.set(
            setup_diagnostics._Attempt("integration", "library_history", timing)
        )
        try:
            jobs = [setup_diagnostics.setup_work(call) for _ in range(17)]
            self.assertTrue(all(type(job) is setup_work.SetupWork for job in jobs[:16]))
            self.assertEqual(jobs[0].stage, "library_history")
            self.assertIs(jobs[-1], call)
            timing.finish("returned")
            self.assertIs(setup_diagnostics.setup_work(call), call)
        finally:
            setup_diagnostics._CURRENT.reset(token)
            timing.timer.cancel()

    async def test_actual_worker_keeps_typed_failure_and_returns_same_value(self):
        async def executor(call):
            return call()

        service = LibraryService(object(), executor)
        result = object()
        job = setup_work.SetupWork(lambda: result, "integration", "library_start")
        with patch.object(setup_work, "_write") as log:
            outcome = await service._perform(job)
        self.assertIs(outcome.value, result)
        self.assertIsNone(outcome.failure)
        log.assert_called_once()

    async def test_library_substages_do_not_change_entry_retry_classification(self):
        for phase in ("integration", "entry"):
            attempt = setup_diagnostics._Attempt(phase, "attribution")
            token = setup_diagnostics._CURRENT.set(attempt)
            try:
                setup_diagnostics.library_setup_stage("library_start")
                self.assertEqual(
                    attempt.stage, "library_start" if phase == "integration" else "attribution"
                )
            finally:
                setup_diagnostics._CURRENT.reset(token)

    async def test_validation_sections_are_bounded_inclusive_and_retire_after_failure(self):
        now = 0.0
        original = ValueError("synthetic")

        def call():
            nonlocal now
            with setup_work.validation_section("base"):
                now = 2.0
            with setup_work.validation_section("tags"):
                with setup_work.validation_section("rotations"):
                    now = 5.0
            with setup_work.validation_section("untrusted-label"):
                now = 6.0
            raise original

        job = setup_work.SetupWork(call, "integration", "library_start", clock=lambda: now)
        job.dispatch()
        with self.assertRaises(ValueError) as caught:
            job()
        self.assertIs(caught.exception, original)
        self.assertEqual(job.sections, {"base": 2000.0, "tags": 3000.0, "rotations": 3000.0})
        self.assertIsNone(setup_work._CURRENT.get())
        with setup_work.validation_section("base"):
            now = 8.0
        self.assertEqual(job.sections["base"], 2000.0)
