"""In-memory cancellable preview runner, not a board send or HA entity service."""

import asyncio

from .domain.animation import DEFAULT_FLAP_TICKS, plan_timeline, transition_frames
from .domain.message import LogicalMessage


class AnimationPlayer:
    """New targets start from the last rendered frame and invalidate older waits."""

    def __init__(self, source: LogicalMessage, *, wait=asyncio.sleep):
        if not isinstance(source, LogicalMessage):
            raise ValueError("Expected a logical message.")
        self._rendered = source
        self._wait = wait
        self._generation = 0
        self._tasks = set()
        self._active = None
        self._closed = False

    @property
    def rendered(self) -> LogicalMessage:
        """Last displayed complete logical state, never an unrendered target."""
        return self._rendered

    async def async_play(
        self,
        target: LogicalMessage,
        strategy: str = "column",
        *,
        step_size: int = 1,
        appearance: str = "Black",
        group_ticks: int = 0,
        flap_ticks: int = DEFAULT_FLAP_TICKS,
    ):
        if self._closed:
            raise RuntimeError("Animation player is closed.")
        # Validate/plan before superseding a valid animation. Planning is bounded
        # pure work; this adapter is not yet attached to an HA event-loop service.
        frames = plan_timeline(
            self._rendered,
            transition_frames(self._rendered, target, strategy, step_size),
            appearance=appearance,
            group_ticks=group_ticks,
            flap_ticks=flap_ticks,
        )
        self._generation += 1
        generation = self._generation
        if self._active is not None:
            self._active.cancel()
        task = asyncio.create_task(self._run(frames, generation), name="vestahome-preview")
        self._active = task
        self._tasks.add(task)
        try:
            await task
        finally:
            self._tasks.discard(task)
            if self._active is task:
                self._active = None

    async def _run(self, frames, generation):
        for frame in frames:
            await self._wait(frame.delay_ticks / 10_000_000)
            if (
                self._closed
                or generation != self._generation
                or asyncio.current_task().cancelling()
            ):
                raise asyncio.CancelledError()
            self._rendered = frame.message

    async def async_close(self):
        """Close admission, invalidate pending frames and drain every owned task."""
        self._closed = True
        self._generation += 1
        tasks = tuple(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
