"""A real scheduler loop must yield even when an activation fences its next tick."""

import subprocess
import sys
import unittest
from pathlib import Path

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
            check=True,
        )
        self.assertIn("OK", result.stderr)

    def test_signalled_wake_yields_during_activation_running_and_composition(self):
        # The parent watchdog can kill an event-loop starvation regression;
        # an asyncio timeout inside the starved loop could never fire.
        for state in ("activation_pending", "running", "composing"):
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
