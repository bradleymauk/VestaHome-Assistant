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
    if result["product"] == "Flagship":
        result.pop("product")
    return result


def dispatch(
    owner, payload, attribution=None, resolve_actor=None, *, include_saver=False, before_commit=None
):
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
        elif op in ("get", "delete"):
            expected = {"op", "store_id", "revision"} | {
                "get": {"identity"},
                "delete": {"operation_id", "identities", "confirm"},
            }[op]
            if op == "delete" and "original_only" in request:
                if request["original_only"] is not True:
                    raise ValueError()
                expected.add("original_only")
            if set(request) != expected:
                raise ValueError()
            identity(request["store_id"])
            if op == "get":
                identity(request["identity"])
            else:
                if type(request["confirm"]) is not bool or not request["confirm"]:
                    raise ValueError()
                identity(request["operation_id"])
                items = request["identities"]
                if type(items) is not list or not 1 <= len(items) <= 30:
                    raise ValueError()
                for item in items:
                    identity(item)
                if len(set(items)) != len(items):
                    raise ValueError()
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
        owner.initialize(before_create=before_commit)
    receipt = None
    if op == "delete":
        _, committed, count = owner.delete(
            request["store_id"],
            int(request["revision"]),
            request["operation_id"],
            tuple(request["identities"]),
            **({"original_only": True} if request.get("original_only") else {}),
            **(
                {"before_commit": before_commit}
                if before_commit and not request.get("original_only")
                else {}
            ),
        )
        receipt = {
            "operation_id": request["operation_id"],
            "revision": str(committed),
            "deleted_count": count,
        }
    result = project(
        owner,
        request if op == "get" else {"op": "list"},
        attribution,
        resolve_actor,
        include_saver=include_saver,
    )
    if receipt is not None:
        result["deletion"] = receipt
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 16 * 1024:
        raise HistoryError("history_unavailable")
    return encoded


def project(owner, request, attribution, resolve_actor, *, include_saver=False):
    """Read an already validated list or point on its authority worker."""
    from .author_presentation import present_document
    from .owned_merge_history import authors

    if request["op"] not in {"list", "get"}:
        raise HistoryError("invalid_history_request")
    state, summaries = owner.list_metadata()
    result = {
        "store_id": state.store_id,
        "revision": str(state.revision),
        "schema_version": min(state.schema_version, 5),
    }
    if request["op"] == "get":
        if request["store_id"] != state.store_id or int(request["revision"]) != state.revision:
            raise HistoryError("stale_history")
        record = owner.get(request["identity"], state.revision)
        result["record"] = {
            **_summary(record.summary),
            "message": record.message.to_data(),
        }
    else:
        result["entries"] = [_summary(summary) for summary in summaries]
        if not summaries:
            return result
    repository = getattr(owner, "repository", owner)
    imported = authors(repository) if hasattr(repository, "_run") else {}
    return present_document(
        result,
        attribution,
        resolve_actor=resolve_actor,
        imported_actors=imported,
        include_saver=include_saver,
    )
