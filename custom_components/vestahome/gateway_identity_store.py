"""Off-loop explicit identity lifecycle, distinct from approval and receipt stores."""

import os
import sqlite3
import uuid
from contextlib import closing
from dataclasses import replace

from .gateway_approval_store import ApprovalStore, _off_loop
from .gateway_approvals import ApprovalError
from .gateway_identity import CoordinatorIdentity


def _new_id():
    # New independent server IDs, never HA discovery/config-entry identifiers.
    return uuid.uuid4().hex


class IdentityStore(ApprovalStore):
    """Missing first use returns None, never a generated or repaired identity.

    The authoritative owner must also require independent expectation absence
    before first use. Filesystem absence alone cannot prove a fresh installation.
    """

    state_type = CoordinatorIdentity
    application_id = 0x56484749
    schema_version = 1
    filename = "identity.sqlite3"

    def __init__(self, directory, origin):
        super().__init__(directory, origin, "uninitialized")
        self._fresh_read = False

    def _validate_context(self, state):
        if state.origin != self._initial.origin or (
            self._known is not None and state.coordinator != self._known.coordinator
        ):
            raise ApprovalError()

    def load(self):
        _off_loop()
        self._fresh_read, self._loaded = False, None
        try:
            if not self._exists():
                self._fresh_read = True
                return None
            return super().load()
        except OSError, sqlite3.Error, ValueError:
            raise ApprovalError() from None

    def initialize(self, *, identity=None):
        """Exclusive explicit first use; no overwrites, retries or migration."""
        _off_loop()
        if not self._fresh_read:
            raise ApprovalError()
        self._fresh_read = False
        try:
            if self._exists():
                raise ApprovalError()
            if identity is None:
                identity = CoordinatorIdentity(self._initial.origin, _new_id(), _new_id())
            if (
                type(identity) is not CoordinatorIdentity
                or identity.origin != self._initial.origin
                or identity.revision != 1
            ):
                raise ApprovalError()
            self._initial = identity
            self.directory.mkdir(mode=0o700)
            self._observed = True
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                self._initialize(connection)
                self._commit(connection)
            self._loaded = self._known = identity
            return identity
        except OSError, sqlite3.Error, ValueError:
            raise ApprovalError() from None

    def rotate_history(self, expected):
        """Offline reviewed reset only; old approvals/receipts are never rebound."""
        _off_loop()
        if type(expected) is not CoordinatorIdentity or self._loaded != expected:
            raise ApprovalError()
        return self.save(
            expected, replace(expected, history=_new_id(), revision=expected.revision + 1)
        )

    def save(self, expected, proposed):
        if (
            type(expected) is not CoordinatorIdentity
            or type(proposed) is not CoordinatorIdentity
            or proposed.history == expected.history
        ):
            raise ApprovalError()
        return super().save(expected, proposed)
