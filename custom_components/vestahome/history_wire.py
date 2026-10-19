"""Bounded worker-side authenticated History command shape; never a public append."""

import json
from dataclasses import asdict

from .domain.history import HistoryError, identity
from .history_installation import HistoryInstallation

MAX_BYTES = 8192


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise HistoryError("invalid_history_request")
        result[key] = value
    return result


def _summary(value):
    result = asdict(value)
    result["id"] = result.pop("identity")
    return result


def dispatch(owner, payload):
    try:
        if (
            type(payload) is not str
            or not 1 <= len(payload) <= MAX_BYTES
            or len(payload.encode("utf-8")) > MAX_BYTES
        ):
            raise ValueError()
        request = json.loads(payload, object_pairs_hook=_pairs)
        if type(request) is not dict:
            raise ValueError()
        op = request.get("op")
        if (
            op == "initialize"
            and request == {"op": "initialize", "confirm": True}
            and type(request["confirm"]) is bool
        ):
            if type(owner) is not HistoryInstallation:
                raise ValueError()
        elif op == "list" and set(request) == {"op"}:
            pass
        elif op == "get" and set(request) == {"op", "store_id", "revision", "identity"}:
            identity(request["store_id"])
            identity(request["identity"])
            revision = request["revision"]
            if (
                type(revision) is not str
                or len(revision) > 19
                or not revision.isascii()
                or not revision.isdecimal()
                or str(int(revision)) != revision
                or int(revision) >= 2**63
            ):
                raise ValueError()
        else:
            raise ValueError()
    except ValueError, TypeError, RecursionError, UnicodeError:
        raise HistoryError("invalid_history_request") from None
    if op == "initialize":
        owner.initialize()
    state, summaries = owner.list_metadata()
    result = {"store_id": state.store_id, "revision": str(state.revision)}
    if op == "get":
        if request["store_id"] != state.store_id or int(request["revision"]) != state.revision:
            raise HistoryError("stale_history")
        record = owner.get(request["identity"], state.revision)
        result["record"] = {
            **_summary(record.summary),
            "message": json.loads(record.message.to_json()),
        }
    else:
        result["entries"] = [_summary(summary) for summary in summaries]
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 16 * 1024:
        raise HistoryError("history_unavailable")
    return encoded
