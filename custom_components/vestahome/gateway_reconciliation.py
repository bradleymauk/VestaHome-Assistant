"""Read-only candidate receipt metadata; never storage or current authority proof."""

import json
from dataclasses import dataclass

from .gateway_pairing_binding import _epoch, _id
from .gateway_pairing_json import PairingDocument, _constant, _object, _pairs, matches_review

MAX_BYTES = 384 * 1024
COMMON = frozenset(
    {"version", "kind", "coordinator", "history", "client", "challenge", "operationId"}
)


@dataclass(frozen=True, repr=False)
class ReconciliationDocument:
    kind: str
    coordinator: str
    history: str
    client: str
    challenge: str
    operation_id: str
    status: str | None
    revision: str | None
    review: PairingDocument | None
    result: PairingDocument | None


def read_document(data):
    """Original bounded UTF-8 bytes; duplicates at every depth remain detectable."""
    if type(data) is not bytes or len(data) > MAX_BYTES:
        return None
    try:
        return _read(
            json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        )
    except ValueError, RecursionError:
        return None


def _read(value):
    if type(value) is not dict:
        return None
    kind, status = value.get("kind"), value.get("status")
    request = kind in ("reconcile-request", "reconcile-watch")
    committed = status == "committed"
    if (not request and kind != "reconcile-result") or (
        not request and status not in ("committed", "unknown", "expired", "denied")
    ):
        return None
    fields = (
        COMMON
        if request
        else COMMON | ({"status", "revision", "review", "result"} if committed else {"status"})
    )
    if (
        set(value) != fields
        or type(value["version"]) is not int
        or value["version"] != 1
        or any(
            not _id(value[name])
            for name in ("coordinator", "history", "client", "challenge", "operationId")
        )
    ):
        return None
    review, result = None, None
    if committed:
        review, result = _object(value["review"]), _object(value["result"])
        if not _receipt(value, review, result):
            return None
    return ReconciliationDocument(
        kind,
        value["coordinator"],
        value["history"],
        value["client"],
        value["challenge"],
        value["operationId"],
        status,
        value.get("revision"),
        review,
        result,
    )


def _receipt(value, review, result):
    if not matches_review(review, result) or review.operation not in ("pair", "unpair"):
        return False
    committed, previous = _epoch(value["revision"]), int(review.revision)
    return (
        review.coordinator == value["coordinator"]
        and review.client == value["client"]
        and committed is not None
        and committed == previous + 1
        and (review.operation == "unpair" or result.epoch == value["revision"])
    )


def matches_commit(query, review, response):
    """Exact retained lookup/review equality, not a replay or grant activation decision."""
    return (
        type(query) is ReconciliationDocument
        and type(response) is ReconciliationDocument
        and query.kind == "reconcile-request"
        and response.status == "committed"
        and all(
            getattr(query, name) == getattr(response, name)
            for name in ("coordinator", "history", "client", "challenge", "operation_id")
        )
        and matches_review(review, response.result)
    )
