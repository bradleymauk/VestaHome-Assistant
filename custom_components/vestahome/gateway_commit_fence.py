"""A bounded worker-to-loop precommit recheck and one-use memory-only permit."""

import asyncio
import math
import time
from threading import Event, Lock

from .gateway_approval_store import _off_loop
from .gateway_approvals import ApprovalError


class CommitFence:
    """No HA API runs on a worker and no event loop waits for SQLite.

    The short memory-only claim is the authorization linearization boundary.
    Retirement before claim denies commit; after claim COMMIT may already be
    inevitable. Late revocation/cancellation still prevents private delivery.
    The lock is never held during callbacks, waits or disk operations.
    """

    def __init__(self, recheck, *, seconds=30, deadline=None):
        if (
            type(seconds) not in (int, float)
            or not math.isfinite(seconds)
            or not 0 <= seconds <= 30
        ):
            raise ApprovalError()
        self._loop = asyncio.get_running_loop()
        self._recheck = recheck
        self._deadline = time.monotonic() + seconds
        if deadline is not None:
            if type(deadline) not in (int, float) or not math.isfinite(deadline):
                raise ApprovalError()
            self._deadline = min(self._deadline, deadline)
        self._lock = Lock()
        self._valid = True
        self._checked = False
        self._answer = Event()

    def limit(self, deadline):
        """Loop rechecks may shorten, never extend, the principal's expiry bound."""
        if (
            type(deadline) not in (int, float)
            or not math.isfinite(deadline)
            or deadline <= time.monotonic()
        ):
            self.retire()
            raise ApprovalError()
        with self._lock:
            self._deadline = min(self._deadline, deadline)

    def retire(self):
        with self._lock:
            self._valid = False
        self._answer.set()

    def _check_on_loop(self):
        try:
            with self._lock:
                if not self._valid or time.monotonic() >= self._deadline:
                    raise ApprovalError()
            self._recheck()
            with self._lock:
                self._checked = True
        except Exception:
            self.retire()
        finally:
            self._answer.set()

    def claim(self):
        """Called immediately before SQLite COMMIT, once, after its CAS/update."""
        _off_loop()
        try:
            self._loop.call_soon_threadsafe(self._check_on_loop)
            if not self._answer.wait(max(0, self._deadline - time.monotonic())):
                raise ApprovalError()
            with self._lock:
                valid = self._valid and self._checked and time.monotonic() < self._deadline
                self._valid = False
            if not valid:
                raise ApprovalError()
        except Exception:
            self.retire()
            raise ApprovalError() from None
