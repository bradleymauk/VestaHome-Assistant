"""Preview ownership on the normal isolated HA event loop, not an entity API."""

import asyncio

import pytest

from custom_components.vestahome.animation_player import AnimationPlayer
from custom_components.vestahome.domain.message import LogicalMessage


def message(value):
    return LogicalMessage(tuple((value,) * 22 for _ in range(6)))


async def test_preview_completion_on_host_loop(hass):
    async def wait(_delay):
        await asyncio.sleep(0)

    player = AnimationPlayer(message("A"), wait=wait)
    try:
        await player.async_play(message("B"), strategy="row", step_size=2)
        assert player.rendered == message("B")
    finally:
        await player.async_close()


async def test_preview_close_drains_host_task_without_rendering(hass):
    started, drained = asyncio.Event(), asyncio.Event()

    async def wait(_delay):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            drained.set()

    player = AnimationPlayer(message("A"), wait=wait)
    task = asyncio.create_task(player.async_play(message("B")))
    try:
        await asyncio.wait_for(started.wait(), 2)
        await player.async_close()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert drained.is_set()
        assert player.rendered == message("A")
        with pytest.raises(RuntimeError):
            await player.async_play(message("B"))
    finally:
        await player.async_close()
        await asyncio.gather(task, return_exceptions=True)
