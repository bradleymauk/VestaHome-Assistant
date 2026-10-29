"""Strict version-two owned Library boundary; actor/role are never request fields."""

import json
from dataclasses import dataclass

from . import library_catalog_wire as catalog_wire
from . import library_wire as wire
from .attribution_store import attributed
from .connected_library_authority import AccessContext
from .domain.connected_access import Resource, evaluate
from .domain.library import LibraryError, _identity
from .domain.library_names import normalize_name


@dataclass(frozen=True, slots=True, repr=False)
class QuietRequest:
    access: AccessContext
    request: dict


@dataclass(frozen=True, slots=True, repr=False)
class ManagementRequest:
    access: AccessContext
    request: dict


@dataclass(frozen=True, slots=True, repr=False)
class ScheduleRequest:
    access: AccessContext
    request: dict


def is_request(payload):
    if type(payload) is not bytes or len(payload) > wire.REQUEST_BYTES:
        return False
    try:
        value = wire.parse(payload.decode("utf-8"))
        return (
            type(value) is dict
            and type(value.get("version")) is int
            and value["version"] == 2
            and "op" in value
        )
    except ValueError, UnicodeError:
        return False


def arguments(command, value):
    if command in {"set_privacy", "copy"}:
        required = {"identity", "revision"} | (
            {"private"} if command == "set_privacy" else {"name", "category_id"}
        )
        wire.fields(value, required, {"private"} if command == "copy" else set())
        result = dict(
            identity=_identity(value["identity"]),
            revision=wire.counter(value["revision"], positive=True),
        )
        if command == "copy":
            result.update(
                name=normalize_name(value["name"]), category_id=_identity(value["category_id"])
            )
    elif command == "create":
        wire.fields(value, {"name", "category_id", "message"}, {"private"})
        result = catalog_wire.arguments(
            command, {key: part for key, part in value.items() if key != "private"}
        )
        result["private"] = False
    else:
        return catalog_wire.arguments(command, value)
    if "private" in value:
        if type(value["private"]) is not bool:
            raise LibraryError("invalid_operation")
        result["private"] = value["private"]
    return result


def parse(payload):
    value = wire.parse(payload)
    if type(value) is not dict or type(value.get("version")) is not int or value["version"] != 2:
        raise LibraryError("unsupported_connected_library")
    op = value.get("op")
    if type(op) is not str:
        raise LibraryError("invalid_operation")
    result = dict(op=op)
    if op in {
        "schedules",
        "schedule_initialize",
        "schedule_get",
        "schedule_change",
        "schedule_original",
        "schedule_reauthorize",
    }:
        result["collection"] = _identity(value.pop("collection", None))
    if op in {"prepare", "execute"}:
        required = {"version", "op", "command", "arguments", "generation", "collection"}
        if op == "execute":
            required |= {"token", "confirmed"}
        wire.fields(value, required)
        result.update(
            command=value["command"],
            arguments=arguments(value["command"], value["arguments"]),
            generation=wire.counter(value["generation"]),
            collection=_identity(value["collection"]),
        )
        if op == "execute":
            if type(value["confirmed"]) is not bool:
                raise LibraryError("invalid_operation")
            result.update(token=wire.token(value["token"]), confirmed=value["confirmed"])
    elif op == "reconcile":
        wire.fields(value, {"version", "op", "token"})
        result["token"] = wire.token(value["token"])
    elif op in {"get", "review_original"}:
        wire.fields(value, {"version", "op", "identity"})
        result["identity"] = _identity(value["identity"])
    elif op == "find_name":
        wire.fields(value, {"version", "op", "name"})
        result["name"] = normalize_name(value["name"])
    elif op == "quiet_hours_update":
        wire.fields(value, {"version", "op", "operation", "revision", "quiet_hours", "collection"})
        if type(value["quiet_hours"]) is not dict:
            raise LibraryError("invalid_operation")
        result.update(
            operation=_identity(value["operation"]),
            revision=wire.counter(value["revision"], positive=True),
            quiet_hours=value["quiet_hours"],
            collection=_identity(value["collection"]),
        )
    elif op == "quiet_hours_original":
        wire.fields(value, {"version", "op", "operation"})
        result["operation"] = _identity(value["operation"])
    elif op == "policy_watch":
        wire.fields(value, {"version", "op", "revision"})
        result["revision"] = wire.counter(value["revision"])
    elif op == "computer_status":
        wire.fields(value, {"version", "op"})
    elif op == "computer_review":
        wire.fields(value, {"version", "op", "kind", "source", "target"}, {"role"})
        result.update({key: part for key, part in value.items() if key not in {"version", "op"}})
    elif op == "computer_commit":
        wire.fields(value, {"version", "op", "operation", "review", "confirmed"})
        if type(value["review"]) is not dict or type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_operation")
        result.update(
            operation=_identity(value["operation"]),
            review=value["review"],
            confirmed=value["confirmed"],
        )
    elif op == "computer_original":
        wire.fields(value, {"version", "op", "operation"})
        result["operation"] = _identity(value["operation"])
    elif op == "computer_restore_review":
        wire.fields(value, {"version", "op", "revision", "confirmed"})
        if type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_operation")
        result.update(revision=wire.counter(value["revision"]), confirmed=value["confirmed"])
    elif op in {"schedules", "schedule_initialize"}:
        wire.fields(
            value, {"version", "op"} | ({"confirmed"} if op == "schedule_initialize" else set())
        )
        if op == "schedule_initialize":
            if value["confirmed"] is not True:
                raise LibraryError("invalid_operation")
            result["confirmed"] = True
    elif op == "schedule_original":
        wire.fields(value, {"version", "op", "store_id", "operation"})
        result.update(
            store_id=_identity(value["store_id"]), operation=_identity(value["operation"])
        )
    elif op == "schedule_reauthorize":
        wire.fields(value, {"version", "op", "id", "generation", "operation", "confirmed"})
        if type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_operation")
        result.update(
            id=_identity(value["id"]),
            generation=str(wire.counter(value["generation"])),
            operation=_identity(value["operation"]),
            confirmed=value["confirmed"],
        )
    elif op == "schedule_get":
        wire.fields(value, {"version", "op", "id", "generation"})
        result.update(id=_identity(value["id"]), generation=str(wire.counter(value["generation"])))
    elif op == "schedule_change":
        from .schedule_wire import parse as schedule_parse

        wire.fields(value, {"version", "op", "change", "private", "confirmed"})
        if type(value["private"]) is not bool or type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_operation")
        change = schedule_parse(json.dumps(value["change"]))
        if change["op"] not in {"create", "edit", "delete", "publish_now"}:
            raise LibraryError("invalid_operation")
        result.update(change=change, private=value["private"], confirmed=value["confirmed"])
    elif op in {"policy", "quiet_hours", "binding"}:
        wire.fields(value, {"version", "op"})
    elif op in {"items", "categories"}:
        optional = {"limit", "cursor"} | ({"category_id", "trashed"} if op == "items" else set())
        wire.fields(value, {"version", "op"}, optional)
        limit = value.get("limit", 32)
        if type(limit) is not int or not 1 <= limit <= 64:
            raise LibraryError("invalid_page")
        result.update(
            limit=limit,
            cursor=wire._cursor(value.get("cursor"), ("catalog-categories", "catalog-items")),
        )
        if op == "items":
            trashed = value.get("trashed", False)
            if type(trashed) is not bool:
                raise LibraryError("invalid_page")
            category = value.get("category_id")
            result.update(
                trashed=trashed, category_id=None if category is None else _identity(category)
            )
    else:
        raise LibraryError("invalid_operation")
    return result


def token_data(token):
    return dict(collection_id=token.collection_id, sequence=str(token.sequence), nonce=token.nonce)


def outcome(result):
    if result is None:
        return None
    return dict(
        generation=str(result.generation),
        references=[[identity, str(revision)] for identity, revision in result.references],
        affected=result.affected,
    )


def dispatch(repository, authority, actor, payload, fence, attribution=None):
    request = parse(payload)
    access = authority.capture(
        actor, restore_review=request["op"] in {"computer_restore_review", "computer_status"}
    )
    op = request.pop("op")
    if op in {
        "schedules",
        "schedule_initialize",
        "schedule_get",
        "schedule_change",
        "schedule_original",
        "schedule_reauthorize",
    }:
        return ScheduleRequest(access, request | {"op": op})
    if op == "policy_watch" or op.startswith("computer_"):
        if op != "policy_watch" and not access.actor.controller:
            raise LibraryError("connected_unauthorized")
        return ManagementRequest(access, dict(op=op, **request))
    if op in {"quiet_hours", "quiet_hours_update", "quiet_hours_original"}:
        action = "ManageQuietHours" if op == "quiet_hours_update" else "ViewQuietHours"
        if evaluate(access.principal, action, Resource("SharedSettings")) != "Allowed":
            raise LibraryError("connected_unauthorized")
        return QuietRequest(access, request | {"op": op})
    if op == "prepare":
        token, warning = repository.prepare(access, **request, before_commit=fence.claim)
        result = dict(token=token_data(token), confirmation_required=warning)
    elif op == "execute":
        action = "create" if request["command"] == "copy" else request["command"]
        with attributed(
            attribution,
            actor.user if actor.controller else actor.client,
            action,
            request["token"].nonce,
        ):
            result = outcome(repository.execute(access, **request, before_commit=fence.claim))
    elif op == "reconcile":
        result = outcome(repository.reconcile(access, **request))
    else:
        result = repository.query(access, request | {"op": op})
    return json.dumps(dict(version=2, result=result), ensure_ascii=True, separators=(",", ":"))
