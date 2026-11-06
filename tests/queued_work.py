"""Assert blocked work is cancellable without releasing an admitted SQL operation."""

import asyncio


async def assert_queued(case, operation):
    task = asyncio.create_task(operation)
    try:
        await asyncio.sleep(0)
        case.assertFalse(task.done(), "Work must queue until the retained operation settles.")
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    case.assertTrue(task.cancelled())
