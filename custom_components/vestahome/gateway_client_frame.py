"""Candidate Resume history framing; assertions never establish installation trust."""

import json
from dataclasses import dataclass

from .gateway_exchange import MAX_BYTES
from .gateway_pairing_binding import _epoch, _id
from .gateway_pairing_json import _constant, _object, _pairs


@dataclass(frozen=True, repr=False)
class ResumeFrame:
    """Exact saved client context; origin comes only from trusted host composition."""

    kind: str
    client: str
    challenge: str
    coordinator: str
    history: str
    identity_revision: str
    message: object


def read_resume(data):
    """Admit original bounded UTF-8 including duplicates at every nesting level."""
    if type(data) is not bytes or len(data) > MAX_BYTES:
        return None
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        if type(value) is not dict:
            return None
        kind = value.get("kind")
        member = {
            "resume-request": "request",
            "approval-watch": "request",
            "resume-result": "result",
        }.get(kind)
        if (
            member is None
            or set(value)
            != {
                "version",
                "kind",
                "client",
                "challenge",
                "coordinator",
                "history",
                "identityRevision",
                member,
            }
            or type(value["version"]) is not int
            or value["version"] != 1
            or any(
                not _id(value[name]) for name in ("client", "challenge", "coordinator", "history")
            )
            or _epoch(value["identityRevision"]) in (None, 0)
        ):
            return None
        message = _object(value[member])
        if (
            message is None
            or message.kind != member
            or message.operation != "resume"
            or any(
                getattr(message, name) != value[name]
                for name in ("client", "challenge", "coordinator")
            )
        ):
            return None
        return ResumeFrame(
            kind,
            value["client"],
            value["challenge"],
            value["coordinator"],
            value["history"],
            value["identityRevision"],
            message,
        )
    except ValueError, TypeError, RecursionError:
        return None


def matches_resume(request, response):
    """Exact retained context comparison, never transport proof or callback consumption."""
    return (
        type(request) is ResumeFrame
        and type(response) is ResumeFrame
        and request.kind == "resume-request"
        and response.kind == "resume-result"
        and request.history == response.history
        and request.identity_revision == response.identity_revision
        and all(
            getattr(request.message, name) == getattr(response.message, name)
            for name in (
                "client",
                "coordinator",
                "challenge",
                "epoch",
                "revision",
                "review",
                "scopes",
                "boards",
            )
        )
    )
