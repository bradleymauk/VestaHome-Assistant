"""Bounded authenticated invalidation stream; callers perform ordinary fresh reads."""

import asyncio
import contextvars
import logging

from .library_database import LibraryStorageError
from .refresh_changes import SCOPES

_LOGGER = logging.getLogger(__name__)


class PendingObservation:
    """Reserve the socket before asynchronous authority binding begins."""

    active = True

    def __call__(self):
        self.active = False


def requested_scopes(value):
    if (
        type(value) is not list
        or not 1 <= len(value) <= len(SCOPES)
        or any(type(scope) is not str or scope not in SCOPES for scope in value)
        or len(set(value)) != len(value)
    ):
        raise ValueError("invalid_observation")
    return frozenset(value)


class RefreshObservation:
    """One unacknowledged event and a bounded dirty set, independent of content volume."""

    def __init__(self, connection, identity, scopes, authorize, cleanup):
        self.connection, self.identity = connection, identity
        self.scopes, self.authorize, self.cleanup = scopes, authorize, cleanup
        self.active = True
        self.sequence = 0
        self.outstanding = False
        self.dirty = set(scopes)
        self.task = None
        self.remove = lambda: None

    def __call__(self):
        # HA calls this while walking a snapshot of subscriptions. The bound
        # principal has its own callback in that snapshot and must remain there.
        self.close(defer_cleanup=True)

    def close(self, *, defer_cleanup=False):
        if self.active:
            self.active = False
            self.dirty.clear()
            self._release(self.remove)
            if defer_cleanup:
                asyncio.get_running_loop().call_soon(self._release, self.cleanup)
            else:
                self._release(self.cleanup)

    @staticmethod
    def _release(release):
        try:
            release()
        except Exception:
            _LOGGER.error("Refresh observation cleanup was not confirmed")

    def terminal(self, reason):
        if not self.active:
            return
        self.close()
        self.connection.subscriptions.pop(self.identity, None)
        self.connection.send_event(
            self.identity,
            dict(version=1, subscription=self.identity, closed=True, reason=reason),
        )

    def signal(self, scopes):
        if not self.active:
            return
        if scopes is None:
            self.terminal("unavailable")
            return
        if scopes == {"display"} and "display" not in self.scopes:
            return
        self.dirty.update(self.scopes.intersection(scopes))
        # Recheck authority even while waiting for ACK; revocation is never
        # queued behind a hidden view, protected draft or slow client refresh.
        if self.task is None:
            self.task = asyncio.create_task(
                self._pump(), context=contextvars.Context(), name="vestahome-observation"
            )

    async def _pump(self):
        try:
            if not self.active:
                return
            await self.authorize()
            if not self.active or self.outstanding or not self.dirty:
                return
            if self.sequence >= 2**63 - 1:
                self.terminal("unavailable")
                return
            scopes, self.dirty = sorted(self.dirty), set()
            self.sequence += 1
            self.outstanding = True
            self.connection.send_event(
                self.identity,
                dict(
                    version=1,
                    subscription=self.identity,
                    sequence=str(self.sequence),
                    scopes=scopes,
                ),
            )
        except asyncio.CancelledError:
            self.terminal("unavailable")
        except LibraryStorageError:
            self.terminal("unavailable")
        except Exception:
            self.terminal("authority_changed")
        finally:
            self.task = None

    def acknowledge(self, sequence):
        if (
            not self.active
            or type(sequence) is not str
            or sequence != str(self.sequence)
            or not self.outstanding
        ):
            raise ValueError("invalid_observation_ack")
        self.outstanding = False
        self.signal(())
