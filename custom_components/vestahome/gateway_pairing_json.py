"""Strict offline candidate metadata; no endpoint, permission grant or receipt."""

import json
from dataclasses import dataclass

from .gateway_pairing_binding import _epoch, _id

MAX_BYTES = 160 * 1024
FIELDS = frozenset(
    {
        "version",
        "kind",
        "operation",
        "coordinator",
        "client",
        "challenge",
        "epoch",
        "revision",
        "review",
        "scopes",
        "boards",
    }
)


@dataclass(frozen=True, repr=False)
class PairingDocument:
    """Immutable decoder output, never an authoritative principal or host review."""

    kind: str
    operation: str
    coordinator: str
    client: str
    challenge: str
    epoch: str
    revision: str
    review: str
    scopes: tuple[str, ...]
    boards: tuple[str, ...]
    state: str | None


def _pairs(items):
    result = {}
    for name, value in items:
        if name in result:
            raise ValueError()
        result[name] = value
    return result


def _constant(_value):
    raise ValueError()


def validate_scalars(value, depth=0):
    """Reject invalid UTF-8 scalars and overly nested gateway metadata."""
    if type(value) is str:
        value.encode("utf-8")
    elif type(value) in (dict, list):
        if depth >= 8:
            raise ValueError()
        if type(value) is dict:
            for key, part in value.items():
                key.encode("utf-8")
                validate_scalars(part, depth + 1)
        else:
            for part in value:
                validate_scalars(part, depth + 1)


def read_document(data):
    """Bounded exact-field UTF-8 JSON; invalid/private inputs return no metadata."""
    if type(data) is not bytes or len(data) > MAX_BYTES:
        return None
    try:
        return _object(
            json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        )
    except ValueError, RecursionError:
        return None


def _object(value):
    if type(value) is not dict or value.get("kind") not in ("request", "review", "result"):
        return None
    kind = value["kind"]
    if (
        set(value) != FIELDS | ({"state"} if kind == "result" else set())
        or type(value["version"]) is not int
        or value["version"] != 1
        or any(not _id(value[name]) for name in ("coordinator", "client", "challenge", "review"))
    ):
        return None
    epoch, revision = _epoch(value["epoch"]), _epoch(value["revision"])
    scopes, boards = value["scopes"], value["boards"]
    if (
        epoch is None
        or revision is None
        or not _operation(kind, value["operation"], epoch, revision, value.get("state"))
        or not _list(scopes, 3, True)
        or not _list(boards, 1024, False)
    ):
        return None
    return PairingDocument(
        kind,
        value["operation"],
        value["coordinator"],
        value["client"],
        value["challenge"],
        value["epoch"],
        value["revision"],
        value["review"],
        tuple(scopes),
        tuple(boards),
        value.get("state"),
    )


def _operation(kind, operation, epoch, revision, state):
    if operation not in ("pair", "resume", "unpair"):
        return False
    if kind != "result":
        return epoch == 0 if operation == "pair" else 0 < epoch <= revision
    return epoch > 0 and (
        operation == "pair"
        and state == "approved"
        and epoch > revision
        or operation == "resume"
        and state == "resumed"
        and epoch <= revision
        or operation == "unpair"
        and state == "unpaired"
        and epoch <= revision
    )


def _list(value, maximum, scopes):
    if type(value) is not list or len(value) > maximum or (scopes and not value):
        return False
    if any(
        not (item in ("board-profile", "content", "credential") if scopes else _id(item))
        for item in value
    ):
        return False
    return all(left < right for left, right in zip(value, value[1:], strict=False))


def matches_review(review, result):
    """Exact reviewed metadata, not authentication, callback consumption or activation."""
    return (
        type(review) is PairingDocument
        and type(result) is PairingDocument
        and review.kind == "review"
        and result.kind == "result"
        and all(
            getattr(review, name) == getattr(result, name)
            for name in (
                "operation",
                "coordinator",
                "client",
                "challenge",
                "revision",
                "review",
                "scopes",
                "boards",
            )
        )
        and (review.operation == "pair" or review.epoch == result.epoch)
    )
