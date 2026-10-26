"""Unregistered read-only admission seam; no WebSocket command, SQL or cache wiring."""

import asyncio
from dataclasses import dataclass

from .gateway_authorization import GatewayAuthorizationError
from .gateway_snapshot_stamp import SnapshotStamp

# Bounds one host/worker transfer, not a Library size or a frozen page wire schema.
MAX_PAGE_BYTES = 256 * 1024


class LibraryReadError(Exception):
    """Fixed failure without identities, private content or upstream parser text."""

    def __init__(self):
        super().__init__("library_read_unavailable")


@dataclass(frozen=True, slots=True, repr=False)
class SnapshotReadPage:
    """Worker-owned immutable bytes and stamp from ONE coherent read transaction.

    Bytes are opaque here: a future adapter must validate the logical page schema
    before delivery. This boundary is not a serializer or a public sync endpoint.
    """

    stamp: SnapshotStamp
    payload: bytes

    def __post_init__(self):
        if (
            type(self.stamp) is not SnapshotStamp
            or type(self.payload) is not bytes
            or not 1 <= len(self.payload) <= MAX_PAGE_BYTES
        ):
            raise LibraryReadError()


class LibraryReadSession:
    """Borrowed principal/owners; caller closes the principal in its own finally.

    Capture only after trusted pairing approval and coordinator validation. Each
    read rechecks before work and synchronous delivery, pins the first collection
    generation, and never upgrades a content grant to mutation authority. A failed
    attempt retires the whole download; staged cache bytes must be discarded.
    """

    def __init__(self, principal, pairings, coordinator, installation_owner, client):
        self._loop = asyncio.get_running_loop()
        self._authorization = pairings.admit(principal, client, "content")
        self._identity = coordinator.capture_read(installation_owner)
        self._stamp = None
        self._busy, self._closed = False, False
        self._check()

    def _check(self):
        task = asyncio.current_task()
        if (
            asyncio.get_running_loop() is not self._loop
            or self._closed
            or (task is not None and task.cancelling())
        ):
            raise LibraryReadError()
        self._authorization.check()
        self._identity.check()

    def close(self):
        """Retire delivery synchronously; this does not cancel or release a worker."""
        if asyncio.get_running_loop() is not self._loop:
            raise LibraryReadError()
        self._closed = True

    @property
    def stamp(self):
        """Pinned transaction metadata only; never establishes authority."""
        return self._stamp

    async def read_library(self, service, request, deliver):
        """Compose authorized delivery with the Library's retained SQL worker.

        This is a host API, not a network dispatcher. No arbitrary read callback,
        database handle or worker-owned transaction escapes into presentation.
        """

        async def reader(expected):
            return await service.async_gateway_read(self._identity.identity, request, expected)

        await self.read(reader, deliver)

    async def read_portable(self, service, request, deliver):
        """Compose response-v1 emission with the same pre/post-await authority checks."""

        async def reader(expected):
            return await service.async_gateway_portable_read(
                self._identity.identity, request, expected
            )

        await self.read(reader, deliver)

    async def read(self, reader, deliver):
        """Run one host-owned async reader and deliver synchronously after fencing.

        Reader receives the pinned stamp (None for the first page) and owns its
        bounded transaction/cancellation drain. No caller-controlled callable may
        cross a network boundary. Deliver must only stage validated cache data;
        it cannot await, publish, mutate shared records or mark a cache complete.
        """
        if self._busy:
            raise LibraryReadError()
        self._busy = True
        try:
            self._check()
            page = await reader(self._stamp)
            self._check()
            identity = self._identity.identity
            if (
                type(page) is not SnapshotReadPage
                or (page.stamp.coordinator, page.stamp.history)
                != (identity.coordinator, identity.history)
                or (self._stamp is not None and page.stamp != self._stamp)
            ):
                raise LibraryReadError()
            self._stamp = page.stamp
            deliver(page)
        except asyncio.CancelledError:
            self._closed = True
            raise
        except Exception as error:
            self._closed = True
            if isinstance(error, GatewayAuthorizationError):
                raise
            raise LibraryReadError() from None
        finally:
            self._busy = False
