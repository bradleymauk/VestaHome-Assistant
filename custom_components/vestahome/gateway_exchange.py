"""Offline candidate exchange admission; no dispatch, identity source or grants."""

import json
from dataclasses import dataclass

from .gateway_pairing_binding import _id
from .gateway_pairing_json import (
    PairingDocument,
    _constant,
    _object,
    _pairs,
    matches_review,
)
from .gateway_reconciliation import _receipt

MAX_BYTES = 384 * 1024
COMMON = frozenset({"version", "kind", "client", "challenge"})
MUTATION = COMMON | {"coordinator", "history", "operationId"}


@dataclass(frozen=True, repr=False)
class ExchangeDocument:
    """Immutable assertions/correlation only, never trusted principal or authority."""

    kind: str
    client: str
    challenge: str
    coordinator: str | None
    history: str | None
    operation_id: str | None
    revision: str | None
    request: PairingDocument | None
    review: PairingDocument | None
    result: PairingDocument | None
    operation: str | None
    code: str | None


def read_document(data):
    """Decode original bounded UTF-8, returning no submitted/parser text on failure."""
    if type(data) is not bytes or len(data) > MAX_BYTES:
        return None
    try:
        return _read(
            json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        )
    except ValueError, RecursionError:
        return None


def read_pairing_review_recovery(data):
    """Decode a separate request to recover review, never a mutation submission."""
    if type(data) is not bytes or len(data) > MAX_BYTES:
        return None
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        if type(value) is not dict:
            return None
        kind = value.get("kind")
        if kind not in ("recover-pair-review", "recover-unpair-review"):
            return None
        operation = "pair" if kind == "recover-pair-review" else "unpair"
        value["kind"] = "mutation-request"
        document = _read(value)
        if document is None or document.request.operation != operation:
            return None
        return json.dumps(value, separators=(",", ":")).encode(), document
    except ValueError, RecursionError:
        return None


def _fields(kind, operation):
    if kind == "describe-request":
        return COMMON
    if kind == "describe-result":
        return COMMON | {"coordinator", "history"}
    if kind == "mutation-request":
        return MUTATION | {"request"}
    if kind == "mutation-result":
        return MUTATION | {"revision", "review", "result"}
    if kind == "failure":
        if operation in ("describe", "resume"):
            return COMMON | {"operation", "code"}
        if operation in ("pair", "unpair", "reconcile"):
            return COMMON | {"operation", "code", "operationId"}
    return None


def _read(value):
    if type(value) is not dict:
        return None
    kind, operation = value.get("kind"), value.get("operation")
    fields = _fields(kind, operation)
    if (
        fields is None
        or set(value) != fields
        or type(value["version"]) is not int
        or value["version"] != 1
        or any(not _id(value[name]) for name in ("client", "challenge"))
        or "coordinator" in fields
        and any(not _id(value[name]) for name in ("coordinator", "history"))
        or "operationId" in fields
        and not _id(value["operationId"])
    ):
        return None
    request, review, result = None, None, None
    if kind == "mutation-request":
        request = _object(value["request"])
        if not _request(value, request):
            return None
    if kind == "mutation-result":
        review, result = _object(value["review"]), _object(value["result"])
        if not _receipt(value, review, result) or review.challenge != value["challenge"]:
            return None
    code = value.get("code")
    if kind == "failure" and not (
        code in ("denied", "incompatible", "stale", "unavailable")
        or code == "uncertain"
        and operation in ("pair", "unpair")
    ):
        return None
    return ExchangeDocument(
        kind,
        value["client"],
        value["challenge"],
        value.get("coordinator"),
        value.get("history"),
        value.get("operationId"),
        value.get("revision"),
        request,
        review,
        result,
        operation,
        code,
    )


def _request(value, request):
    return (
        type(request) is PairingDocument
        and request.kind == "request"
        and request.operation in ("pair", "unpair")
        and int(request.revision) < 2**63 - 1
        and all(
            getattr(request, name) == value[name] for name in ("coordinator", "client", "challenge")
        )
    )


def matches_describe(request, response):
    """Correlation only; cannot authenticate or automatically trust an identity."""
    return (
        type(request) is ExchangeDocument
        and type(response) is ExchangeDocument
        and request.kind == "describe-request"
        and response.kind == "describe-result"
        and request.client == response.client
        and request.challenge == response.challenge
    )


def matches_mutation(request, review, response):
    """Exact retained intent/review/receipt comparison; never commits or activates."""
    return (
        type(request) is ExchangeDocument
        and type(response) is ExchangeDocument
        and type(review) is PairingDocument
        and request.kind == "mutation-request"
        and response.kind == "mutation-result"
        and all(
            getattr(request, name) == getattr(response, name)
            for name in ("coordinator", "history", "client", "challenge", "operation_id")
        )
        and review.kind == "review"
        and all(
            getattr(request.request, name) == getattr(review, name)
            for name in (
                "operation",
                "coordinator",
                "client",
                "challenge",
                "epoch",
                "revision",
                "review",
                "scopes",
                "boards",
            )
        )
        and matches_review(review, response.result)
    )


def matches_failure(operation, client, challenge, operation_id, failure):
    """Correlation only: every failure still forbids automatic mutation replay."""
    return (
        type(failure) is ExchangeDocument
        and failure.kind == "failure"
        and failure.operation == operation
        and failure.client == client
        and failure.challenge == challenge
        and failure.operation_id == operation_id
    )
