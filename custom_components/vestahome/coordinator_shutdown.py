"""Native coordinator stop ownership, testable without importing Home Assistant."""

import asyncio

from .errors import LocalApiError


class CoordinatorShutdownError(RuntimeError):
    """Redacted incomplete-cleanup outcome; never a publication retry instruction."""


class CoordinatorShutdown:
    def __init__(self, owner, stop_polling, *, seconds=60):
        self.owner, self.stop_polling, self.seconds = owner, stop_polling, seconds
        self.task = None
        self.tasks = ()
        self.failed = False

    def begin(self):
        owner = self.owner
        # Publish ownership before any listener/cancellation callbacks can reenter.
        self.task = asyncio.create_task(self.drain(), name="vestahome-board-stop")
        self.task.add_done_callback(self.observe)
        owner._closing = True
        owner._generation += 1
        captured = set(owner._verification_tasks)
        captured.update(
            task
            for task in (owner._read_task, owner._send_task, owner._verification_task)
            if task is not None
        )
        self.tasks = tuple(captured)
        for action in (owner._close_presentations, owner._invalidate_readback):
            try:
                action()
            except Exception, asyncio.CancelledError:
                self.failed = True

    @staticmethod
    def observe(task):
        if not task.cancelled():
            task.exception()  # Retrieve even when the public caller has left.

    async def close(self):
        if self.task is None:
            self.begin()
        try:
            async with asyncio.timeout(self.seconds):
                await asyncio.shield(self.task)
        except TimeoutError:
            raise CoordinatorShutdownError("Board shutdown is incomplete.") from None

    async def drain_io(self):
        for task in self.tasks:
            if not task.done() and not getattr(task, "cancelling", lambda: 0)():
                task.cancel()
        if self.tasks:
            results = await asyncio.gather(*self.tasks, return_exceptions=True)
            self.failed |= any(
                isinstance(result, BaseException)
                and not isinstance(result, (asyncio.CancelledError, LocalApiError))
                for result in results
            )
        # Provider completion is not completion of the enclosing observation or
        # acknowledged-publication section. Those owners release this lock last.
        async with self.owner._read_lock:
            pass
        if self.owner._history is not None:
            await self.owner._history.async_close()

    async def drain(self):
        # A blocked/failing HA base stop cannot prevent cancellation and History drain.
        results = await asyncio.gather(
            self.drain_polling(), self.drain_io(), return_exceptions=True
        )
        if self.failed or any(isinstance(result, BaseException) for result in results):
            raise CoordinatorShutdownError("Board shutdown is incomplete.") from None

    async def drain_polling(self):
        # Invoking an adapter callback is itself fallible, before its first await.
        await self.stop_polling()
