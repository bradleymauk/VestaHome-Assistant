"""A real scheduler loop must yield even when an activation fences its next tick."""

import asyncio
import subprocess
import sys
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from tests.test_animation_player import SocketFreeTestLoop

ROOT = Path(__file__).resolve().parents[1]
CHILD = """
import asyncio
import sys
from types import SimpleNamespace
from custom_components.vestahome.schedule_runtime import ScheduleRuntime
from tests.test_animation_player import SocketFreeTestLoop

async def main():
    runtime = ScheduleRuntime(SimpleNamespace(), lambda _target: None, lambda: 'UTC')
    setattr(runtime, sys.argv[1], True)
    runtime.wake.set()
    heartbeat = asyncio.Event()
    asyncio.get_running_loop().call_later(0.02, heartbeat.set)
    runtime.start()
    await heartbeat.wait()
    tasks = runtime.begin_close()
    await runtime.wait_closed(tasks)
    assert runtime.task.done()
    print('heartbeat and shutdown completed')

with asyncio.Runner(loop_factory=SocketFreeTestLoop) as runner:
    runner.run(main())
"""
ACTIVATION_CHILD = """
import asyncio
import unittest
from tests.test_connected_target_activation import ConnectedTargetActivationTests

class ActivationLiveness(ConnectedTargetActivationTests):
    async def test_repeated_activation_with_real_timer(self):
        await self.setup_native()
        scheduler = self.scheduler
        scheduler.start()
        try:
            for _ in range(4):
                await self.activate()
                # This callback cannot run if the real scheduler monopolizes
                # the loop after activation has signalled its wake event.
                heartbeat = asyncio.Event()
                self._asyncioRunner.get_loop().call_later(0.01, heartbeat.set)
                await heartbeat.wait()
            self.assertFalse(scheduler.task.done())
        finally:
            await scheduler.wait_closed(scheduler.begin_close())

case = ActivationLiveness('test_repeated_activation_with_real_timer')
result = unittest.TextTestRunner().run(unittest.TestSuite([case]))
raise SystemExit(not result.wasSuccessful())
"""


class ScheduleLivenessTests(unittest.TestCase):
    def test_repeated_native_activation_keeps_real_scheduler_timer_responsive(self):
        result = subprocess.run(
            [sys.executable, "-B", "-W", "error", "-c", ACTIVATION_CHILD],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OK", result.stderr)

    def test_signalled_wake_yields_during_activation_running_and_composition(self):
        # The parent watchdog can kill an event-loop starvation regression;
        # an asyncio timeout inside the starved loop could never fire.
        for state in ("activation_pending", "_scanner", "composing"):
            with self.subTest(state=state):
                result = subprocess.run(
                    [sys.executable, "-B", "-W", "error", "-c", CHILD, state],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=True,
                )
                self.assertEqual(result.stdout.strip(), "heartbeat and shutdown completed")
                self.assertEqual(result.stderr, "")


class ScheduleDiagnosticTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    async def test_virtual_note_uses_the_existing_tick_and_admission(self):
        from datetime import UTC, datetime

        now = datetime(2026, 11, 30, 12, tzinfo=UTC)
        calls = []
        entered, release = asyncio.Event(), asyncio.Event()

        @asynccontextmanager
        async def review(active, *, review_active, admission):
            self.assertFalse(review_active)
            admission()
            calls.append(active)
            entered.set()
            await release.wait()
            admission()
            yield None

        def snapshot(observed):
            self.assertEqual(observed, now)
            calls.append("shared snapshot")
            return {"state": "ready", "entries": []}

        async def call(method):
            return method()

        service = SimpleNamespace(_call=call, _schedules=SimpleNamespace(read_due=snapshot))
        runtime = ScheduleRuntime(
            service,
            lambda _: None,
            lambda: "UTC",
            clock=lambda: now,
            virtual_note_host=SimpleNamespace(
                note_playground=SimpleNamespace(review_scheduled_frame=review),
                connected_library=None,
            ),
        )
        self.addAsyncCleanup(runtime.close)
        tick = asyncio.create_task(runtime.tick())
        try:
            await asyncio.wait_for(entered.wait(), timeout=3)
            self.assertTrue(await runtime.tick())
            self.assertEqual(calls, ["shared snapshot", now, "shared snapshot"])
            runtime.invalidate()
        finally:
            release.set()
            self.assertIsNone(await tick)
        self.assertEqual(calls, ["shared snapshot", now, "shared snapshot"])
        self.assertTrue(await runtime.tick())
        self.assertEqual(calls, ["shared snapshot", now, "shared snapshot", "shared snapshot", now])

    async def test_rotation_source_backpressure_reports_code_then_complete_tick_recovery(self):
        snapshot_read = asyncio.Event()
        failed = False

        async def reconcile():
            nonlocal failed
            if not failed:
                failed = True
                runtime.wake.set()
                raise LibraryStorageError("library_busy")

        def snapshot(_now):
            snapshot_read.set()
            return {"state": "ready", "connected": {}, "entries": []}

        async def call(method):
            return method()

        service = SimpleNamespace(
            _call=call,
            _schedules=SimpleNamespace(read_due=snapshot),
            connected_schedules=SimpleNamespace(reconcile_rotation_sources=reconcile),
        )
        runtime = ScheduleRuntime(service, lambda _: None, lambda: "UTC")
        self.addAsyncCleanup(runtime.close)
        with self.assertLogs("custom_components.vestahome.schedule_runtime", "INFO") as logs:
            runtime.start()
            await asyncio.wait_for(snapshot_read.wait(), timeout=3)
        self.assertEqual(
            [record.getMessage() for record in logs.records],
            [
                "Schedule tick failed: stage=rotation_sources type=LibraryStorageError code=library_busy",
                "Schedule tick recovered: previous_stage=rotation_sources",
            ],
        )
