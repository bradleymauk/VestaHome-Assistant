"""Private single-request journal for pending unpair review."""

import asyncio
import json
import os
import tempfile
from functools import partial
from hashlib import sha256
from pathlib import Path

from .gateway_exchange import MAX_BYTES


class UnpairReviewStore:
    def __init__(self, path, execute):
        self.path, self.execute = path, execute
        self._lock = asyncio.Lock()

    async def _run(self, operation):
        async with self._lock:
            worker = asyncio.ensure_future(self.execute(operation))
            try:
                return await asyncio.shield(worker)
            except asyncio.CancelledError:
                await worker
                raise

    async def drain(self):
        async with self._lock:
            pass

    def _denial(self, binding):
        key = sha256(json.dumps(binding, sort_keys=True).encode("utf-8")).hexdigest()
        return UnpairReviewStore(self.path.with_name(f"unpair-denied-{key}.json"), self.execute)

    async def async_deny(self, submission, principal):
        binding = self._binding(submission, principal)
        await self._run(partial(self._denial(binding)._write, binding))

    async def async_is_denied(self, submission, principal):
        binding = self._binding(submission, principal)
        return await self._run(self._denial(binding)._load) == binding

    @staticmethod
    def _binding(submission, principal):
        return {
            "operation": submission.operation_id,
            "coordinator": submission.coordinator,
            "history": submission.history,
            "client": submission.client,
            "user": principal.user_id,
            "token": principal.token_id,
        }

    async def async_load(self):
        return await self._run(self._load)

    def _load(self):
        try:
            with self.path.open("rb") as source:
                data = source.read(6 * MAX_BYTES + 1025)
        except FileNotFoundError:
            return None
        if len(data) > 6 * MAX_BYTES + 1024:
            return None
        try:
            return json.loads(data)
        except ValueError, RecursionError:
            return None

    async def async_save(self, value):
        await self._run(partial(self._write, value))

    def _write(self, value):
        descriptor, temporary = tempfile.mkstemp(prefix=".unpair-", dir=self.path.parent)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as destination:
                json.dump(value, destination, separators=(",", ":"))
                destination.flush()
                os.fsync(destination.fileno())
            os.replace(temporary, self.path)
            self._sync_parent()
        finally:
            Path(temporary).unlink(missing_ok=True)

    async def async_remove(self):
        await self._run(self._remove)

    def _remove(self):
        self.path.unlink(missing_ok=True)
        self._sync_parent()

    def _sync_parent(self):
        if os.name == "posix":
            descriptor = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
