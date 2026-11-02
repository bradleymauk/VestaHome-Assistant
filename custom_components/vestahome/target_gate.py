"""Loop-owned target arbitration; retain holders/waiters, never idle identities."""

import asyncio


class _Entry:
    __slots__ = ("lock", "references")

    def __init__(self):
        self.lock = asyncio.Lock()
        self.references = 0


class TargetGate:
    def __init__(self, entries, key):
        self.entries, self.key = entries, key
        self.entry = None
        self.held = False

    def locked(self):
        entry = self.entries.get(self.key)
        return entry is not None and entry.lock.locked()

    async def acquire(self):
        if self.entry is not None:
            raise RuntimeError("Target lease is already admitted.")
        entry = self.entries.get(self.key)
        if entry is None:
            self.entries[self.key] = entry = _Entry()
        entry.references += 1
        self.entry = entry
        try:
            await entry.lock.acquire()
            self.held = True
            return True
        except BaseException:
            self._drop()
            raise

    def _drop(self):
        entry, self.entry = self.entry, None
        entry.references -= 1
        if not entry.references:
            del self.entries[self.key]

    def release(self):
        if not self.held:
            raise RuntimeError("Target lease is not held.")
        self.held = False
        self.entry.lock.release()
        self._drop()

    async def __aenter__(self):
        await self.acquire()
        return self

    async def __aexit__(self, *args):
        self.release()
