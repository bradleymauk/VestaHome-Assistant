"""Unregistered authoritative lifecycle seam over private identity and ledger.

No production paths, HA setup, Describe, grant activation or checkpoint provider.
"""

import asyncio
import os
from pathlib import Path
from threading import Lock
from weakref import WeakValueDictionary

from .gateway_approvals import ApprovalError
from .gateway_identity import ExpectedCheckpoint
from .gateway_ledger_store import LedgerStore

_OWNERS = WeakValueDictionary()
_OWNER_LOCK = Lock()


class CoordinatorOwner:
    """One loop/owner per installation and paths, inactive until explicit validation.

    The independent checkpoint provider is synchronous, trusted host state, not
    request JSON or a checkpoint automatically captured from a restored store.
    Maintenance/writes require suspension. This slice is not a mutable production
    ledger composition or a cross-process filesystem/revocation notification.
    The predicate is only composed with read-only ledger work here; mutation
    wiring requires independent checkpoint advancement/uncertainty orchestration.
    """

    def __init__(self, identity_store, ledger_directory, execute, installation_owner, expected):
        self._loop = asyncio.get_running_loop()
        if not Path(ledger_directory).is_absolute():
            raise ApprovalError()
        self.store, self.execute = identity_store, execute
        self._owner, self._expected = installation_owner, expected
        # Lexical normalization does no filesystem I/O on the event loop. Store
        # workers separately reject reparse/symlink parents before native opens.
        self._keys = tuple(
            os.path.normcase(os.path.abspath(path))
            for path in (identity_store.directory, ledger_directory)
        )
        self._ledger_directory = ledger_directory
        self._active = None
        self._pending = None
        self._generation = 0
        self._deadline = None
        self._commit_fences = set()
        self.closed = False
        with _OWNER_LOCK:
            if self._keys[0] == self._keys[1] or any(key in _OWNERS for key in self._keys):
                raise ApprovalError()
            # Paths alone cannot prevent a second authority for the same trusted
            # installation from selecting a different pair of directories.
            self._keys += (("installation", id(installation_owner)),)
            if self._keys[-1] in _OWNERS:
                raise ApprovalError()
            for key in self._keys:
                _OWNERS[key] = self

    @property
    def busy(self):
        return self._pending is not None and not self._pending.done()

    @property
    def validated_identity(self):
        """Trusted adapter input only; no disk read, authentication or wire schema."""
        active = self._active
        if active is None or not self.is_current(
            self._owner, active.identity.coordinator, active.identity.history
        ):
            raise ApprovalError()
        return active.identity

    def capture_read(self, installation_owner):
        """Capture current authority without creating, resuming or persisting it.

        The lease also fences a suspend/reactivate cycle with identical durable
        IDs. A response's advertised IDs alone cannot revive an earlier read.
        """
        identity = self.validated_identity
        if installation_owner is not self._owner:
            raise ApprovalError()
        return CoordinatorReadLease(self, identity, self._generation)

    def _check(self):
        try:
            task = asyncio.current_task()
            if (
                asyncio.get_running_loop() is not self._loop
                or self.closed
                or (task is not None and task.cancelling())
            ):
                raise ApprovalError()
        except RuntimeError:
            raise ApprovalError() from None

    def _expectation(self):
        self._check()
        try:
            expected = self._expected()
            if expected is not None and type(expected) is not ExpectedCheckpoint:
                raise ApprovalError()
            return expected
        except Exception:
            self._active = None
            raise ApprovalError() from None

    def suspend(self):
        """Retire admission synchronously before any restore/reset/write awaits."""
        self._check()
        self._generation += 1
        self._active = None
        for fence in self._commit_fences:
            fence.retire()

    def begin_commit(self, installation_owner):
        """Retire reads, then pin this stopped generation for guarded host work.

        The guarded checkpoint/ledger owner must supply its separate durable
        transaction protocol. This lease alone authorizes no store write.
        """
        identity = self.capture_read(installation_owner).identity
        self.suspend()
        return CoordinatorCommitLease(self, identity, self._generation)

    def is_current(self, owner, coordinator, history):
        """Loop-owned predicate for retained callers; never generates authority."""
        try:
            self._check()
            active = self._active
            if active is None or self._expectation() != active:
                self._active = None
                return False
            return owner is self._owner and (coordinator, history) == (
                active.identity.coordinator,
                active.identity.history,
            )
        except ApprovalError:
            self._active = None
            return False

    async def _run(self, call, expected):
        self._check()
        if self.busy:
            raise ApprovalError()
        self.suspend()
        generation = self._generation

        async def retained():
            try:
                self._check()
                if self._expectation() != expected:
                    raise ApprovalError()
                return await self.execute(call)
            except Exception, asyncio.CancelledError:
                return None
            finally:
                if self.closed:
                    self._release()

        self._pending = asyncio.create_task(retained(), name="vestahome-gateway-identity")
        result = await asyncio.shield(self._pending)
        self._check()
        if result is None or self._generation != generation or self._expectation() != expected:
            raise ApprovalError()
        return result

    async def initialize(self):
        """Explicit first use only with no independently known installation."""
        self._check()
        if self._expectation() is not None:
            self.suspend()
            raise ApprovalError()

        def initialize():
            if self.store.load() is not None:
                raise ApprovalError()
            return self.store.initialize()

        return await self._run(initialize, None)

    async def read_identity(self):
        """Trusted management read, not Describe or admission; creates nothing."""
        expected = self._expectation()
        result = await self._run(lambda: (self.store.load(),), expected)
        return result[0]

    async def activate(self):
        """Explicit exact checkpoint reconciliation, never ordinary startup resume."""
        self._check()
        expected = self._expectation()
        if expected is None:
            self.suspend()
            raise ApprovalError()

        def load():
            identity = self.store.load()
            if identity is None:
                raise ApprovalError()
            ledger = LedgerStore(
                self._ledger_directory, identity.origin, identity.coordinator, identity.history
            ).load()
            if not expected.matches(identity, ledger):
                raise ApprovalError()
            return identity

        identity = await self._run(load, expected)
        self._active = expected
        return identity

    async def rotate_history(self, reviewed_identity):
        """Explicit stopped-ledger review; never migrates/rebinds old receipts."""
        self._check()
        expected = self._expectation()
        if expected is None or expected.identity != reviewed_identity:
            self.suspend()
            raise ApprovalError()

        def rotate():
            if self.store.load() != reviewed_identity:
                raise ApprovalError()
            return self.store.rotate_history(reviewed_identity)

        return await self._run(rotate, expected)

    def _release(self):
        with _OWNER_LOCK:
            for key in self._keys:
                if _OWNERS.get(key) is self:
                    del _OWNERS[key]

    async def async_stop(self):
        if asyncio.get_running_loop() is not self._loop:
            raise ApprovalError()
        self.closed, self._active = True, None
        for fence in self._commit_fences:
            fence.retire()
        self._generation += 1
        if self._deadline is None:
            self._deadline = self._loop.time() + 60
        if self.busy:
            try:
                async with asyncio.timeout_at(self._deadline):
                    await asyncio.shield(self._pending)
            except TimeoutError:
                return
        self._release()


class CoordinatorReadLease:
    """Loop-only current-generation proof; no filesystem access or wire grant."""

    def __init__(self, owner, identity, generation):
        self._owner, self.identity, self._generation = owner, identity, generation

    def check(self):
        owner = self._owner
        if owner.validated_identity != self.identity or owner._generation != self._generation:
            raise ApprovalError()

    def watch_commit(self, fence):
        """Fence content work across suspension; this lease alone grants no writes."""
        self.check()
        self._owner._commit_fences.add(fence)
        return lambda: self._owner._commit_fences.discard(fence)


class CoordinatorCommitLease:
    """Loop-only stopped-generation fence; later maintenance invalidates it."""

    def __init__(self, owner, identity, generation):
        self._owner, self.identity, self._generation = owner, identity, generation

    def check(self):
        owner = self._owner
        owner._check()
        if owner._active is not None or owner._generation != self._generation:
            raise ApprovalError()

    def watch_commit(self, fence):
        """Later suspend/stop retires the memory permit before the worker claim."""
        self.check()
        self._owner._commit_fences.add(fence)
        return lambda: self._owner._commit_fences.discard(fence)
