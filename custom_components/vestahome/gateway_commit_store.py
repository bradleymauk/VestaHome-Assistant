"""Independent prepared checkpoint and serialized ledger observation/commit."""

import sqlite3
from contextlib import closing

from .gateway_approval_store import ApprovalStore, _off_loop
from .gateway_approvals import ApprovalError
from .gateway_checkpoint_store import CheckpointStore
from .gateway_commit_checkpoint import CommitCheckpoint


class CommitCheckpointStore(ApprovalStore):
    """Separate format/path, no automatic conversion or missing-state reset.

    A checkpoint writer lock spans ledger observation and optional ledger commit.
    Thus another cooperating process cannot settle an intent as aborted while
    its writer can still commit. The files are NOT one atomic transaction.
    """

    state_type = CommitCheckpoint
    application_id = 0x56484747
    schema_version = 1
    filename = "guarded-checkpoint.sqlite3"
    require_separate_paths = CheckpointStore.require_separate_paths

    def __init__(self, directory, origin, coordinator, *, first_use):
        if type(first_use) is not bool:
            raise ApprovalError()
        super().__init__(directory, origin, coordinator)
        self._initial = CommitCheckpoint(origin, coordinator)
        self._observed = not first_use

    def load(self):
        record = super().load()
        if self._observed and record.checkpoint is None:
            self._loaded = None
            raise ApprovalError()
        return record

    def save(self, expected, proposed):
        """Seed, prepare, or clear completed enrollment under the checkpoint CAS."""
        if type(expected) is not CommitCheckpoint or type(proposed) is not CommitCheckpoint:
            raise ApprovalError()
        if expected.revision == 0:
            valid = expected.seed(proposed.checkpoint)
        elif proposed.pending is None:
            valid = expected.finish_enrollment()
        else:
            valid = expected.prepare(expected.checkpoint, proposed.pending, proposed.enrollment)
        if proposed != valid:
            raise ApprovalError()
        return super().save(expected, proposed)

    def settle(self, expected, observe, *, before_commit=None):
        """Run trusted off-loop observation/work under the checkpoint writer lock.

        observe returns only an exact observed checkpoint. On any exception,
        including a post-ledger-commit fault, pending state remains for recovery.
        """
        _off_loop()
        if type(expected) is not CommitCheckpoint or expected.pending is None:
            raise ApprovalError()
        if self._loaded != expected:
            raise ApprovalError()
        self._loaded = None
        try:
            if not self._exists():
                raise ApprovalError()
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                if self._read(connection) != expected:
                    raise ApprovalError()
                proposed = expected.settle(observe())
                self._write(connection, proposed.encode())
                if before_commit is not None:
                    before_commit()
                self._commit(connection)
            self._loaded = self._known = proposed
            return proposed
        except OSError, sqlite3.Error, ValueError:
            raise ApprovalError() from None
