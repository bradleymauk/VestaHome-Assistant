"""Pending unpair reviews and exact denials in the private gateway ledger."""

import asyncio
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from functools import partial

from .gateway_approval_store import _off_loop
from .gateway_approvals import ApprovalError
from .gateway_exchange import ExchangeDocument
from .gateway_pairing_binding import _id
from .gateway_pairing_json import PairingDocument

MAX_DENIALS = 4096
DENIED_TABLE = (
    "CREATE TABLE unpair_denials(operation TEXT NOT NULL,client TEXT NOT NULL,"
    "user TEXT NOT NULL,token TEXT NOT NULL,PRIMARY KEY(operation,client,user,token)) STRICT, WITHOUT ROWID"
)
PENDING_TABLE = (
    "CREATE TABLE unpair_pending(singleton INTEGER PRIMARY KEY CHECK(singleton=1),"
    "operation TEXT NOT NULL,client TEXT NOT NULL,user TEXT NOT NULL,token TEXT NOT NULL,"
    "challenge TEXT NOT NULL,review TEXT NOT NULL,epoch INTEGER NOT NULL CHECK(epoch>0),"
    "revision INTEGER NOT NULL CHECK(epoch<=revision)) STRICT"
)
DENIAL_LOOKUP = "SELECT 1 FROM unpair_denials WHERE operation=? AND client=? AND user=? AND token=?"
PENDING_DELETE = "DELETE FROM unpair_pending WHERE operation=? AND client=? AND user=? AND token=?"


@dataclass(frozen=True, slots=True, repr=False)
class PendingUnpairReview:
    submission: ExchangeDocument
    user: str
    token: str


def validate_unpair_review(ledger, submission, user, token):
    request = submission.request
    row = next((row for row in ledger.approvals.rows if row.client == request.client), None)
    if (
        any(item.operation_id == submission.operation_id for item in ledger.receipts)
        or row is None
        or (row.user, row.token) != (user, token)
        or str(row.epoch) != request.epoch
        or row.scopes != frozenset(request.scopes)
        or row.boards != frozenset(request.boards)
        or str(ledger.approvals.revision) != request.revision
    ):
        raise ApprovalError()


class UnpairReviewStore:
    def __init__(self, ledger, execute):
        self._ledger, self.execute = ledger, execute
        self._lock = asyncio.Lock()

    async def _run(self, operation, *, write=False):
        async with self._lock:
            worker = asyncio.ensure_future(
                self.execute(partial(self._transaction, operation, write))
            )
            try:
                return await asyncio.shield(worker)
            except asyncio.CancelledError:
                await worker
                raise

    async def drain(self):
        async with self._lock:
            pass

    def _transaction(self, operation, write):
        _off_loop()
        try:
            if not self._ledger._exists():
                raise ApprovalError()
            with closing(self._ledger._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                state = self._ledger._read(connection)
                result = operation(connection, state)
                if write:
                    self._commit(connection)
                return result
        except OSError, sqlite3.Error, ValueError:
            raise ApprovalError() from None

    def _commit(self, connection):
        connection.execute("COMMIT")

    @staticmethod
    def _binding(state, submission, user, token):
        if (submission.coordinator, submission.history) != (state.coordinator, state.history):
            raise ApprovalError()
        key = submission.operation_id, submission.client, user, token
        if not all(map(_id, key)):
            raise ApprovalError()
        return key

    async def async_deny(self, submission, principal):
        user, token = principal.user_id, principal.token_id

        def deny(connection, state):
            binding = self._binding(state, submission, user, token)
            if connection.execute(DENIAL_LOOKUP, binding).fetchone() is None:
                validate_unpair_review(state, submission, user, token)
                if (
                    connection.execute("SELECT count(*) FROM unpair_denials").fetchone()[0]
                    >= MAX_DENIALS
                ):
                    raise ApprovalError()
                connection.execute("INSERT INTO unpair_denials VALUES(?,?,?,?)", binding)
            connection.execute(PENDING_DELETE, binding)

        await self._run(deny, write=True)

    async def async_is_denied(self, submission, principal):
        user, token = principal.user_id, principal.token_id

        def denied(connection, state):
            binding = self._binding(state, submission, user, token)
            return connection.execute(DENIAL_LOOKUP, binding).fetchone() is not None

        return await self._run(denied)

    async def async_load(self):
        def load(connection, state):
            row = connection.execute(
                "SELECT operation,client,user,token,challenge,review,epoch,revision "
                "FROM unpair_pending WHERE singleton=1"
            ).fetchone()
            if row is None:
                return None
            operation, client, user, token, challenge, review, epoch, revision = row
            if not all(map(_id, (operation, client, user, token, challenge, review))):
                raise ApprovalError()
            registration = next((row for row in state.approvals.rows if row.client == client), None)
            if (
                registration is None
                or (registration.user, registration.token, registration.epoch)
                != (user, token, epoch)
                or state.approvals.revision != revision
                or any(receipt.operation_id == operation for receipt in state.receipts)
            ):
                return None
            request = PairingDocument(
                "request",
                "unpair",
                state.coordinator,
                client,
                challenge,
                str(epoch),
                str(revision),
                review,
                tuple(sorted(registration.scopes)),
                tuple(sorted(registration.boards)),
                None,
            )
            submission = ExchangeDocument(
                "mutation-request",
                client,
                challenge,
                state.coordinator,
                state.history,
                operation,
                None,
                request,
                None,
                None,
                None,
                None,
            )
            return PendingUnpairReview(submission, user, token)

        return await self._run(load)

    async def async_save(self, submission, principal):
        user, token = principal.user_id, principal.token_id

        def save(connection, state):
            binding = self._binding(state, submission, user, token)
            validate_unpair_review(state, submission, user, token)
            if connection.execute(DENIAL_LOOKUP, binding).fetchone() is not None:
                raise ApprovalError()
            connection.execute(
                "INSERT INTO unpair_pending VALUES(1,?,?,?,?,?,?,?,?) ON CONFLICT(singleton) DO UPDATE SET "
                "operation=excluded.operation,client=excluded.client,user=excluded.user,token=excluded.token,"
                "challenge=excluded.challenge,review=excluded.review,epoch=excluded.epoch,revision=excluded.revision",
                (
                    *binding,
                    submission.challenge,
                    submission.request.review,
                    int(submission.request.epoch),
                    int(submission.request.revision),
                ),
            )

        await self._run(save, write=True)
