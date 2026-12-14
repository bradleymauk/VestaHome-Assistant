"""Unregistered new-format ledger: approval and receipt share one SQLite CAS."""

import os
import sqlite3
from contextlib import closing

from .gateway_approval_store import ApprovalStore, _off_loop
from .gateway_approvals import ApprovalError
from .gateway_ledger import LedgerState
from .gateway_unpair_store import DENIAL_LOOKUP, DENIED_TABLE, PENDING_DELETE, PENDING_TABLE


class LedgerStore(ApprovalStore):
    """Requires a separate explicit first-use directory; never imports approvals v1."""

    state_type = LedgerState
    application_id = 0x5648474C
    schema_version = 3
    filename = "ledger.sqlite3"
    table_names = ("approvals", "unpair_denials", "unpair_pending")

    def __init__(self, directory, origin, coordinator, history):
        super().__init__(directory, origin, coordinator)
        self._initial = LedgerState(origin, coordinator, history)

    def initialize(self):
        """Explicit fresh empty-ledger creation after a successful absent read."""
        _off_loop()
        if self._observed or self._loaded != self._initial or self._known != self._initial:
            raise ApprovalError()
        try:
            if self._exists():
                raise ApprovalError()
            self.directory.mkdir(mode=0o700)
            self._observed = True
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                self._initialize(connection)
                self._commit(connection)
            self._loaded = self._known = self._initial
            return self._initial
        except OSError, sqlite3.Error, ValueError:
            raise ApprovalError() from None

    def _read(self, connection):
        state = super()._read(connection)
        schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE name IN ('unpair_denials','unpair_pending') "
            "ORDER BY name"
        ).fetchall()
        if state.history != self._initial.history or schema != [(DENIED_TABLE,), (PENDING_TABLE,)]:
            raise ApprovalError()
        return state

    def _initialize(self, connection):
        super()._initialize(connection)
        connection.execute(DENIED_TABLE)
        connection.execute(PENDING_TABLE)

    def _write_transaction(self, connection, payload, expected, proposed):
        super()._write_transaction(connection, payload, expected, proposed)
        if proposed.approvals.revision == expected.approvals.revision:
            return
        receipt = next(
            item for item in proposed.receipts if item.revision == proposed.approvals.revision
        )
        if receipt.review.operation == "unpair":
            binding = receipt.operation_id, receipt.client, receipt.user, receipt.token
            if connection.execute(DENIAL_LOOKUP, binding).fetchone() is not None:
                raise ApprovalError()
            connection.execute(PENDING_DELETE, binding)

    def save(self, expected, proposed, *, before_commit=None):
        """Accept exactly one reviewed mutation or one explicit retirement."""
        if type(expected) is not LedgerState or type(proposed) is not LedgerState:
            raise ApprovalError()
        added = [
            item
            for item in proposed.receipts
            if item.operation_id not in {old.operation_id for old in expected.receipts}
        ]
        if len(added) == 1 and added[0].review is not None:
            item = added[0]
            valid = expected.commit(item.operation_id, item.user, item.token, item.review)
        else:
            changed = [item for item in proposed.receipts if item not in expected.receipts]
            if len(changed) != 1:
                raise ApprovalError()
            valid = expected.retire(changed[0].operation_id)
        if proposed != valid:
            raise ApprovalError()
        return super().save(expected, proposed, before_commit=before_commit)
