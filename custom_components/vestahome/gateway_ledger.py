"""Offline atomic approval/receipt model; never a submission or grant authority."""

import json
from dataclasses import dataclass, replace

from .gateway_approvals import MAX_BYTES, MAX_REVISION, ApprovalError, ApprovalState
from .gateway_authorization import GatewayAuthorizationError, _identity
from .gateway_pairing_json import PairingDocument, _constant, _object, _pairs
from .gateway_reconciliation import ReconciliationDocument, _receipt

# A fail-closed local storage budget, not automatic eviction or wire capacity.
MAX_OPERATIONS = 1024


def _document(document):
    if type(document) is not PairingDocument:
        raise ApprovalError()
    value = {
        name: getattr(document, name)
        for name in (
            "kind",
            "operation",
            "coordinator",
            "client",
            "challenge",
            "epoch",
            "revision",
            "review",
            "state",
        )
    }
    value.update(version=1, scopes=list(document.scopes), boards=list(document.boards))
    if document.kind != "result":
        del value["state"]
    if _object(value) != document:
        raise ApprovalError()
    return value


@dataclass(frozen=True, repr=False)
class Receipt:
    """Original trusted principal IDs; retirement preserves ownership and identity."""

    operation_id: str
    user: str
    token: str
    client: str
    revision: int
    review: PairingDocument | None
    result: PairingDocument | None


@dataclass(frozen=True, repr=False)
class LedgerState:
    """Version two is explicit new storage, never a version-one migration."""

    origin: str
    coordinator: str
    history: str
    revision: int = 0
    approvals: ApprovalState | None = None
    receipts: tuple[Receipt, ...] = ()

    def __post_init__(self):
        try:
            _identity(self.history)
            if self.approvals is None:
                object.__setattr__(self, "approvals", ApprovalState(self.origin, self.coordinator))
            if (
                type(self.approvals) is not ApprovalState
                or self.approvals.origin != self.origin
                or self.approvals.coordinator != self.coordinator
                or type(self.revision) is not int
                or not self.approvals.revision <= self.revision <= MAX_REVISION
                or type(self.receipts) is not tuple
                or len(self.receipts) > MAX_OPERATIONS
            ):
                raise ApprovalError()
            identities, revisions = [], []
            for item in self.receipts:
                if type(item) is not Receipt:
                    raise ApprovalError()
                for value in (item.operation_id, item.user, item.token, item.client):
                    _identity(value)
                if (
                    type(item.revision) is not int
                    or not 0 < item.revision <= self.approvals.revision
                ):
                    raise ApprovalError()
                if item.review is not None or item.result is not None:
                    _document(item.review)
                    _document(item.result)
                    if not _receipt(
                        {
                            "coordinator": self.coordinator,
                            "client": item.client,
                            "revision": str(item.revision),
                        },
                        item.review,
                        item.result,
                    ):
                        raise ApprovalError()
                identities.append(item.operation_id)
                revisions.append(item.revision)
            # Every registry mutation has one receipt or marker, including Unpair.
            if (
                identities != sorted(set(identities))
                or len(revisions) != self.approvals.revision
                or sorted(revisions) != list(range(1, self.approvals.revision + 1))
            ):
                raise ApprovalError()
        except GatewayAuthorizationError, TypeError, ValueError, AttributeError:
            raise ApprovalError() from None

    def commit(self, operation_id, user, token, review):
        """Trusted host inputs only; duplicate identities never execute again."""
        try:
            for value in (operation_id, user, token):
                _identity(value)
            _document(review)
            if (
                review.kind != "review"
                or review.coordinator != self.coordinator
                or int(review.revision) != self.approvals.revision
                or any(item.operation_id == operation_id for item in self.receipts)
                or len(self.receipts) >= MAX_OPERATIONS
            ):
                raise ApprovalError()
            if review.operation == "pair":
                approvals = self.approvals.approve(
                    user, token, review.client, frozenset(review.scopes), frozenset(review.boards)
                )
                epoch, state = str(approvals.revision), "approved"
            elif review.operation == "unpair":
                rows = [row for row in self.approvals.rows if row.client == review.client]
                if len(rows) != 1 or (
                    rows[0].user,
                    rows[0].token,
                    rows[0].epoch,
                    rows[0].scopes,
                    rows[0].boards,
                ) != (
                    user,
                    token,
                    int(review.epoch),
                    frozenset(review.scopes),
                    frozenset(review.boards),
                ):
                    raise ApprovalError()
                approvals = self.approvals.unpair(review.client, int(review.epoch))
                epoch, state = review.epoch, "unpaired"
            else:
                raise ApprovalError()
            result = replace(review, kind="result", epoch=epoch, state=state)
            receipt = Receipt(
                operation_id, user, token, review.client, approvals.revision, review, result
            )
            return replace(
                self,
                revision=self.revision + 1,
                approvals=approvals,
                receipts=tuple(
                    sorted((*self.receipts, receipt), key=lambda item: item.operation_id)
                ),
            )
        except GatewayAuthorizationError, TypeError, ValueError, AttributeError:
            raise ApprovalError() from None

    def retire(self, operation_id):
        """Explicit offline maintenance only; no timer, deletion or ID reuse."""
        rows = [item for item in self.receipts if item.operation_id == operation_id]
        if len(rows) != 1 or rows[0].review is None:
            raise ApprovalError()
        return replace(
            self,
            revision=self.revision + 1,
            receipts=tuple(
                replace(item, review=None, result=None)
                if item.operation_id == operation_id
                else item
                for item in self.receipts
            ),
        )

    def lookup(self, user, token, query):
        """Pure filtering, not fresh authorization; caller must check live identity."""
        try:
            _identity(user)
            _identity(token)
            if (
                type(query) is not ReconciliationDocument
                or query.kind != "reconcile-request"
                or query.coordinator != self.coordinator
                or query.history != self.history
                or any(
                    value is not None
                    for value in (query.status, query.revision, query.review, query.result)
                )
            ):
                raise ApprovalError()
            for value in (query.client, query.challenge, query.operation_id):
                _identity(value)
            rows = [
                item
                for item in self.receipts
                if (item.operation_id, item.user, item.token, item.client)
                == (query.operation_id, user, token, query.client)
            ]
            row = rows[0] if rows else None
            return ReconciliationDocument(
                "reconcile-result",
                self.coordinator,
                self.history,
                query.client,
                query.challenge,
                query.operation_id,
                "unknown" if row is None else "expired" if row.review is None else "committed",
                str(row.revision) if row is not None and row.review is not None else None,
                row.review if row else None,
                row.result if row else None,
            )
        except GatewayAuthorizationError:
            raise ApprovalError() from None

    def encode(self):
        value = {
            "version": 2,
            "origin": self.origin,
            "coordinator": self.coordinator,
            "history": self.history,
            "generation": self.revision,
            "approvals": json.loads(self.approvals.encode()),
            "receipts": [
                {
                    "operationId": item.operation_id,
                    "user": item.user,
                    "token_id": item.token,
                    "client": item.client,
                    "revision": item.revision,
                    "review": _document(item.review) if item.review else None,
                    "result": _document(item.result) if item.result else None,
                }
                for item in self.receipts
            ],
        }
        payload = json.dumps(value, ensure_ascii=True, separators=(",", ":"))
        if len(payload.encode("utf-8")) > MAX_BYTES:
            raise ApprovalError()
        return payload

    @classmethod
    def decode(cls, payload):
        try:
            if type(payload) is not str or len(payload.encode("utf-8")) > MAX_BYTES:
                raise ApprovalError()
            value = json.loads(payload, object_pairs_hook=_pairs, parse_constant=_constant)
            if (
                type(value) is not dict
                or set(value)
                != {
                    "version",
                    "origin",
                    "coordinator",
                    "history",
                    "generation",
                    "approvals",
                    "receipts",
                }
                or type(value["version"]) is not int
                or value["version"] != 2
                or type(value["receipts"]) is not list
                or len(value["receipts"]) > MAX_OPERATIONS
            ):
                raise ApprovalError()
            receipts = []
            for item in value["receipts"]:
                if type(item) is not dict or set(item) != {
                    "operationId",
                    "user",
                    "token_id",
                    "client",
                    "revision",
                    "review",
                    "result",
                }:
                    raise ApprovalError()
                review, result = item["review"], item["result"]
                if (
                    review is not None
                    and _object(review) is None
                    or result is not None
                    and _object(result) is None
                ):
                    raise ApprovalError()
                receipts.append(
                    Receipt(
                        item["operationId"],
                        item["user"],
                        item["token_id"],
                        item["client"],
                        item["revision"],
                        _object(review),
                        _object(result),
                    )
                )
            return cls(
                value["origin"],
                value["coordinator"],
                value["history"],
                value["generation"],
                ApprovalState.decode(json.dumps(value["approvals"])),
                tuple(receipts),
            )
        except ValueError, TypeError, KeyError, RecursionError:
            raise ApprovalError() from None
