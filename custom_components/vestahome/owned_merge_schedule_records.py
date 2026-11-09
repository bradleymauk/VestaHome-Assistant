"""Durable schedule origin/receipt metadata inside the existing ledger transaction."""

import hashlib
import json
import re

from .domain.library import LibraryError, _identity
from .domain.scheduling import ScheduleError
from .owned_merge import CLOSED, CLOSED_FINGERPRINT, check_operation, closed_receipt


def validate(value):
    if type(value) is not dict or set(value) != {"sources", "origins", "operations"}:
        raise ScheduleError("invalid_schedule_store")
    if any(type(rows) is not dict for rows in value.values()):
        raise ScheduleError("invalid_schedule_store")
    for source, owner in value["sources"].items():
        _identity(source)
        _identity(owner)
    for key, result in value["origins"].items():
        parts = key.split(":")
        if len(parts) != 2:
            raise ScheduleError("invalid_schedule_store")
        for part in parts:
            _identity(part)
        _identity(result["canonical"])
        _identity(result["store"])
        _identity(result["executor"])
        if (
            set(result) != {"canonical", "name", "state", "store", "executor"}
            or result["state"] != "committed"
        ):
            raise ScheduleError("invalid_schedule_store")
    for operation, row in value["operations"].items():
        _identity(operation)
        if type(row) is not dict or set(row) != {
            "actor",
            "fingerprint",
            "source",
            "identity",
            "result",
        }:
            raise ScheduleError("invalid_schedule_store")
        if any(
            type(row[key]) is not str or re.fullmatch("[a-f0-9]{64}", row[key]) is None
            for key in ("actor", "fingerprint")
        ):
            raise ScheduleError("invalid_schedule_store")
        _identity(row["source"])
        _identity(row["identity"])
        if row["source"] not in value["sources"]:
            raise ScheduleError("invalid_schedule_store")
        validate_receipt(operation, row)


def validate_receipt(operation, row):
    result = row["result"]
    expected = {
        "collection",
        "source",
        "kind",
        "identity",
        "operation",
        "canonical",
        "name",
        "state",
        "reason",
        "store",
        "executor",
        "generation",
    }
    if (
        type(result) is not dict
        or set(result) != expected
        or result["kind"] != "schedule"
        or result["operation"] != operation
        or result["source"] != row["source"]
        or result["identity"] != row["identity"]
    ):
        raise ScheduleError("invalid_schedule_store")
    for key in ("collection", "source", "identity", "operation", "store", "executor"):
        _identity(result[key])
    from .domain.library_names import normalize_name

    normalize_name(result["name"])
    counter = result["generation"]
    if (
        type(counter) is not str
        or not counter.isascii()
        or not counter.isdecimal()
        or str(int(counter)) != counter
        or not 0 <= int(counter) < 2**63
    ):
        raise ScheduleError("invalid_schedule_store")
    if result["state"] == "committed":
        _identity(result["canonical"])
        if result["reason"] is not None:
            raise ScheduleError("invalid_schedule_store")
    elif (
        result["state"] != "held"
        or result["canonical"] is not None
        or result["reason"]
        not in {
            "merge_schedule_context",
            "merge_schedule_target",
            "merge_schedule_time",
            "merge_schedule_capacity",
            "merge_schedule_identity",
            "merge_schedule_source",
            CLOSED,
        }
    ):
        raise ScheduleError("invalid_schedule_store")


def admit(value, access, request, *, create):
    merges = value.get("merges")
    if merges is None:
        if not create:
            return None
        merges = value["merges"] = dict(sources={}, origins={}, operations={})
    source = request["source"]
    owner = merges["sources"].get(source)
    if owner is None:
        if not create:
            return None
        merges["sources"][source] = access.principal.group
    elif access.owner(owner) != access.principal.group:
        raise LibraryError("connected_unauthorized")
    return merges


def lookup(merges, access, request):
    if merges is None:
        return None
    if request["op"] in {"merge_original", "merge_resolve"}:
        row = merges["operations"].get(request["operation"])
        if row is None:
            return None
        if (row["actor"], row["source"], row["identity"]) != (
            access.actor.digest.hex(),
            request["source"],
            request["identity"],
        ):
            raise LibraryError("connected_unauthorized")
        return row["result"]
    return merges["origins"].get(request["source"] + ":" + request["identity"])


def resolve(value, access, request, *, legacy=False):
    merges = admit(value, access, request, create=True)
    previous = lookup(merges, access, request)
    if previous is not None:
        return previous
    check_operation(access, request, first_resolution=not legacy)
    result = closed_receipt(request)
    result.update(
        store=value["store_id"],
        executor=value["connected"]["executor"],
        generation=str(value["generation"] + 1),
    )
    retain(merges, access, request, CLOSED_FINGERPRINT, result)
    value["generation"] += 1
    return result


def apply(value, access, request, create):
    check_operation(access, request)
    merges = admit(value, access, request, create=True)
    fingerprint = hashlib.sha256(
        json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    previous = merges["operations"].get(request["operation"])
    if previous is not None:
        if previous["fingerprint"] == CLOSED_FINGERPRINT or (
            previous["actor"],
            previous["fingerprint"],
        ) != (access.actor.digest.hex(), fingerprint):
            raise LibraryError("operation_mismatch")
        return previous["result"]
    key = request["source"] + ":" + request["identity"]
    origin = merges["origins"].get(key)
    reason = None
    if origin is None:
        try:
            canonical = create()
            origin = dict(
                canonical=canonical,
                name=request["entry"]["name"],
                state="committed",
                store=value["store_id"],
                executor=value["connected"]["executor"],
            )
            merges["origins"][key] = origin
        except LibraryError as error:
            if not error.code.startswith("merge_schedule_"):
                raise
            reason = error.code
    result = {
        key: request[key] for key in ("collection", "source", "kind", "identity", "operation")
    }
    result.update(
        canonical=None if origin is None else origin["canonical"],
        name=request["entry"]["name"] if origin is None else origin["name"],
        state="held" if reason else "committed",
        reason=reason,
        store=value["store_id"],
        executor=value["connected"]["executor"],
        generation=str(value["generation"] + 1),
    )
    retain(merges, access, request, fingerprint, result)
    value["generation"] += 1
    return result


def retain(merges, access, request, fingerprint, result):
    merges["operations"][request["operation"]] = dict(
        actor=access.actor.digest.hex(),
        fingerprint=fingerprint,
        source=request["source"],
        identity=request["identity"],
        result=result,
    )
