"""Explicit-path checkpoint persistence; no default path or backup independence claim."""

import os

from .gateway_approval_store import ApprovalStore
from .gateway_approvals import ApprovalError
from .gateway_checkpoint import CheckpointRecord


class CheckpointStore(ApprovalStore):
    """Distinct private format with inherited off-loop, corruption and CAS guards.

    The host must independently decide first use, not derive it from missing
    files. Known installations refuse missing state after restart. Merely placing
    this store in another directory does not prove independent restore history.
    """

    state_type = CheckpointRecord
    application_id = 0x56484743
    schema_version = 1
    filename = "checkpoint.sqlite3"

    def __init__(self, directory, origin, coordinator, *, first_use):
        if type(first_use) is not bool:
            raise ApprovalError()
        super().__init__(directory, origin, coordinator)
        self._initial = CheckpointRecord(origin, coordinator)
        self._observed = not first_use

    def require_separate_paths(self, *directories):
        """Lexical scope check only; inherited worker opens reject reparse/symlink paths."""
        target = os.path.normcase(os.path.abspath(self.directory))
        for directory in directories:
            if not os.path.isabs(directory):
                raise ApprovalError()
            other = os.path.normcase(os.path.abspath(directory))
            try:
                common = os.path.commonpath((target, other))
            except ValueError:
                continue  # Distinct drives cannot be nested.
            if common in (target, other):
                raise ApprovalError()

    def save(self, expected, proposed):
        if (
            type(expected) is not CheckpointRecord
            or type(proposed) is not CheckpointRecord
            or expected.advance(proposed.checkpoint) != proposed
        ):
            raise ApprovalError()
        return super().save(expected, proposed)

    def load(self):
        record = super().load()
        if self._observed and record.checkpoint is None:
            self._loaded = None
            raise ApprovalError()
        return record
