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

    async def test_clocks_separate_queue_executor_work_and_loop_return(self):
        now = 0.0
        result = object()

        def call():
            nonlocal now
            now = 5.0
            return result

        job = setup_work.SetupWork(call, "integration", "library_start", clock=lambda: now)
        now = 1.0
        job.dispatch()
        now = 3.0
        self.assertIs(job(), result)
        now = 9.0
        with patch.object(setup_work, "_write") as log:
            job.returned()
        self.assertEqual(log.call_args.args[0], logging.WARNING)
        self.assertEqual(
            log.call_args.args[2:],
            ("integration", "library_start", 1000.0, 2000.0, 2000.0, 4000.0, 9000.0),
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
