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
from .gateway_approvals import ApprovalError
from .publication_author import ASSISTANT_ACTOR
from .rotation_publication import RotationPublicationRequest


@dataclass(frozen=True, slots=True, repr=False)
class MergeRequest:
    access: AccessContext
    request: dict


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


@dataclass(frozen=True, slots=True, repr=False)
class BoardSettingsRequest:
    access: AccessContext
    request: dict


@dataclass(frozen=True, slots=True, repr=False)
class PublicationRequest:
    access: AccessContext
    request: dict


@dataclass(frozen=True, slots=True, repr=False)
class TargetRequest:
    access: AccessContext
    request: dict


@dataclass(frozen=True, slots=True, repr=False)
class HistoryRequest:
    access: AccessContext
    request: dict


@dataclass(frozen=True, slots=True, repr=False)
class PhysicalImportRequest:
    access: AccessContext
    request: dict


@dataclass(frozen=True, slots=True, repr=False)
class NativeBoardEditRequest:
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
    if type(command) is str and command.startswith("rotation_"):
        from .rotation_commands import arguments as rotation_arguments

        return rotation_arguments(command, value)
    if command == "set_tags":
        return wire.arguments(command, value)
    if command == "overwrite" and type(value) is dict and "transfer_ownership" in value:
        if value["transfer_ownership"] is not True:
            raise LibraryError("invalid_operation")
        result = catalog_wire.arguments(
            command, {key: part for key, part in value.items() if key != "transfer_ownership"}
        )
        return result | {"transfer_ownership": True}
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
    if op.startswith("physical_board_import_"):
        if len(payload.encode("utf-8")) > 16384:
            raise LibraryError("invalid_library_request")
        from .physical_import_wire import parse as physical_parse

        return physical_parse(value)
    if op.startswith("native_board_edit_"):
        from .native_board_edit_wire import parse as native_parse

        return native_parse(value)
    if op in {"schedule_rotation_change", "schedule_rotation_get"}:
        from .rotation_schedule_wire import parse as parse_rotation_schedule

        return parse_rotation_schedule(value)
    if op.startswith("metadata_"):
        from .library_tag_queries import parse as parse_metadata

        return parse_metadata(value)
    if op in {"targets", "targets_activate", "target_current"}:
        wire.fields(
            value,
            {"version", "op", "collection"}
            | ({"target"} if op == "target_current" else set())
            | ({"format"} if op == "targets" and "format" in value else set()),
        )
        result = dict(op=op, collection=_identity(value["collection"]))
        if op == "targets" and "format" in value:
            if type(value["format"]) is not int or value["format"] != 2:
                raise LibraryError("invalid_library_request")
            result["format"] = 2
        if op == "target_current":
            result["target"] = _identity(value["target"])
        return result
    if op in {
        "rotation_execution",
        "rotation_history",
        "rotation_history_get",
        "rotation_deliveries",
        "rotation_history_mixed",
        "rotation_history_hide",
    } or op.startswith("rotation_publish_"):
        from .rotation_publication import parse as parse_publication

        return parse_publication(value)
    if op.startswith("rotation_"):
        from .rotation_queries import parse as parse_rotation

        return parse_rotation(value)
    if op.startswith("merge_"):
        from .owned_merge_wire import parse as merge_parse

        if op in {"merge_legacy_reviews", "merge_legacy_confirm"}:
            required = {"version", "op"}
            if op == "merge_legacy_confirm":
                required.add("review")
            wire.fields(value, required)
            if "review" in value:
                _identity(value["review"])
            return value
        if op in {"merge_legacy_close", "merge_metadata_legacy_close"}:
            from .owned_merge_host import legacy_resolution

            return legacy_resolution(value, merge_parse)
        return merge_parse(value)
    if op in {"history_list", "history_get"}:
        required = {"version", "op", "collection"}
        if op == "history_get":
            required |= {"store_id", "revision", "identity"}
        wire.fields(value, required, {"include_saver"})
        if "include_saver" in value:
            if type(value["include_saver"]) is not bool:
                raise LibraryError("invalid_operation")
            result["include_saver"] = value["include_saver"]
        result["collection"] = _identity(value["collection"])
        if op == "history_get":
            result.update(
                store_id=_identity(value["store_id"]),
                revision=wire.counter(value["revision"]),
                identity=_identity(value["identity"]),
            )
        return result
    if op in {"publish_prepare", "publish_execute", "publish_original"}:
        from .connected_publication import arguments as publication_arguments

        return publication_arguments(value)
    if op in {
        "schedule_rotation_change",
        "schedule_rotation_get",
        "schedules",
        "schedule_initialize",
        "schedule_get",
        "schedule_change",
        "schedule_original",
        "schedule_reauthorize",
        "schedule_retime",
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
    elif op in {"get", "get_category", "get_original_variant", "review_original"}:
        required = {"version", "op", "identity"} | (
            {"color"} if op == "get_original_variant" else set()
        )
        wire.fields(value, required, {"presentation"} if op == "get" else set())
        result["identity"] = _identity(value["identity"])
        if op == "get":
            if type(value.get("presentation", False)) is not bool:
                raise LibraryError("invalid_operation")
            result["presentation"] = value.get("presentation", False)
        if op == "get_original_variant":
            if type(value["color"]) is not str:
                raise LibraryError("invalid_library_request")
            result["color"] = value["color"]
    elif op in {"find_name", "find_original"}:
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
    elif op in {"board_settings", "board_settings_candidates", "board_settings_rooms"}:
        wire.fields(value, {"version", "op", "collection"})
        result["collection"] = _identity(value["collection"])
    elif op == "board_settings_register":
        wire.fields(
            value,
            {
                "version",
                "op",
                "collection",
                "operation",
                "board",
                "revision",
                "review",
                "confirmed",
            },
        )
        if (
            type(value["confirmed"]) is not bool
            or type(value["review"]) is not str
            or len(value["review"]) != 64
            or any(c not in "0123456789abcdef" for c in value["review"])
        ):
            raise LibraryError("invalid_operation")
        result.update(
            collection=_identity(value["collection"]),
            operation=_identity(value["operation"]),
            board=_identity(value["board"]),
            revision=wire.counter(value["revision"], positive=True),
            review=value["review"],
            confirmed=value["confirmed"],
        )
    elif op == "board_settings_apply":
        wire.fields(value, {"version", "op", "collection", "board", "revision", "confirmed"})
        if type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_operation")
        result.update(
            collection=_identity(value["collection"]),
            board=_identity(value["board"]),
            revision=wire.counter(value["revision"], positive=True),
            confirmed=value["confirmed"],
        )
    elif op == "board_settings_initialize":
        wire.fields(value, {"version", "op", "collection", "confirmed", "review"})
        if (
            type(value["confirmed"]) is not bool
            or type(value["review"]) is not str
            or len(value["review"]) != 64
            or any(c not in "0123456789abcdef" for c in value["review"])
        ):
            raise LibraryError("invalid_operation")
        result.update(
            collection=_identity(value["collection"]),
            confirmed=value["confirmed"],
            review=value["review"],
        )
    elif op in {"board_settings_update", "board_settings_original"}:
        required = {"version", "op", "collection", "operation"}
        wire.fields(
            value,
            required | ({"revision", "profile", "confirmed"} if op.endswith("update") else set()),
        )
        result.update(
            collection=_identity(value["collection"]), operation=_identity(value["operation"])
        )
        if op.endswith("update"):
            from .domain.shared_board_profiles import validate_profiles

            if type(value["confirmed"]) is not bool:
                raise LibraryError("invalid_operation")
            try:
                validate_profiles([value["profile"]])
            except Exception:
                raise LibraryError("invalid_operation") from None
            result.update(
                revision=wire.counter(value["revision"], positive=True),
                profile=value["profile"],
                confirmed=value["confirmed"],
            )
    elif op == "computer_status":
        wire.fields(value, {"version", "op"})
    elif op == "computer_auto":
        wire.fields(value, {"version", "op", "operation", "revision", "enabled", "confirmed"})
        if type(value["enabled"]) is not bool or type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_operation")
        result.update(
            operation=_identity(value["operation"]),
            revision=wire.counter(value["revision"]),
            enabled=value["enabled"],
            confirmed=value["confirmed"],
        )
    elif op == "computer_auto_original":
        wire.fields(value, {"version", "op", "operation"})
        result["operation"] = _identity(value["operation"])
    elif op == "client_version":
        wire.fields(value, {"version", "op", "app_version"}, {"label"})
        from .connected_client_version import computer_label, version

        try:
            result["app_version"] = version(value["app_version"])
            if "label" in value:
                result["label"] = computer_label(value["label"])
        except ApprovalError:
            raise LibraryError("invalid_library_request") from None
    elif op == "customization_get":
        wire.fields(value, {"version", "op"})
    elif op == "customization_original":
        wire.fields(value, {"version", "op", "operation"})
        result["operation"] = _identity(value["operation"])
    elif op in {"customization_initialize", "customization_update"}:
        from .connected_customization import field_value, profile

        wire.fields(
            value,
            {"version", "op", "operation"}
            | ({"profile"} if op == "customization_initialize" else {"field", "value"}),
        )
        result["operation"] = _identity(value["operation"])
        try:
            if op == "customization_initialize":
                result["profile"] = profile(value["profile"])
            else:
                if type(value["field"]) is not str:
                    raise ApprovalError()
                result.update(
                    field=value["field"], value=field_value(value["field"], value["value"])
                )
        except ApprovalError, UnicodeError:
            raise LibraryError("invalid_library_request") from None
    elif op == "computer_review":
        wire.fields(value, {"version", "op", "kind", "source", "target"}, {"role", "primary"})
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
            value,
            {"version", "op"}
            | ({"confirmed", "store_id", "generation"} if op == "schedule_initialize" else set()),
            {"timing_edits"} if op == "schedules" else set(),
        )
        if "timing_edits" in value:
            if type(value["timing_edits"]) is not int or value["timing_edits"] != 1:
                raise LibraryError("invalid_operation")
            result["timing_edits"] = 1
        if op == "schedule_initialize":
            if value["confirmed"] is not True:
                raise LibraryError("invalid_operation")
            result["confirmed"] = True
            if (value["store_id"] is None) != (value["generation"] is None):
                raise LibraryError("invalid_operation")
            result["store_id"] = None if value["store_id"] is None else _identity(value["store_id"])
            result["generation"] = (
                None if value["generation"] is None else str(wire.counter(value["generation"]))
            )
    elif op == "schedule_original":
        wire.fields(value, {"version", "op", "store_id", "operation"})
        result.update(
            store_id=_identity(value["store_id"]), operation=_identity(value["operation"])
        )
    elif op == "schedule_retime":
        wire.fields(
            value,
            {
                "version",
                "op",
                "id",
                "revision",
                "store_id",
                "generation",
                "operation",
                "policy_revision",
                "target_id",
                "local",
                "repeat",
                "confirmed",
            },
        )
        from .domain.scheduling import REPEAT, local_time

        local_time(value["local"])
        if (
            type(value["repeat"]) is not str
            or value["repeat"] not in REPEAT
            or type(value["confirmed"]) is not bool
        ):
            raise LibraryError("invalid_operation")
        result.update(
            id=_identity(value["id"]),
            revision=wire.counter(value["revision"]),
            store_id=_identity(value["store_id"]),
            generation=str(wire.counter(value["generation"])),
            operation=_identity(value["operation"]),
            policy_revision=wire.counter(value["policy_revision"]),
            target_id=_identity(value["target_id"]),
            local=value["local"],
            repeat=value["repeat"],
            confirmed=value["confirmed"],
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

        wire.fields(value, {"version", "op", "change", "private", "confirmed"}, {"source_id"})
        if type(value["private"]) is not bool or type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_operation")
        change = schedule_parse(json.dumps(value["change"]))
        if change["op"] not in {"create", "edit", "delete", "publish_now"}:
            raise LibraryError("invalid_operation")
        result.update(change=change, private=value["private"], confirmed=value["confirmed"])
        if "source_id" in value:
            if change["op"] != "create":
                raise LibraryError("invalid_operation")
            result["source_id"] = _identity(value["source_id"])
    elif op == "policy":
        wire.fields(value, {"version", "op"}, {"category_permissions"})
        if "category_permissions" in value:
            if type(value["category_permissions"]) is not int or value["category_permissions"] != 1:
                raise LibraryError("invalid_operation")
            result["category_permissions"] = 1
    elif op in {"quiet_hours", "binding", "deleted_originals"}:
        wire.fields(value, {"version", "op"})
    elif op in {"items", "categories"}:
        optional = {"limit", "cursor", "presentation", "users_only"} | (
            {"category_id", "trashed", "include_details", "recent", "backwards"}
            if op == "items"
            else set()
        )
        wire.fields(value, {"version", "op"}, optional)
        limit = value.get("limit", 32)
        if type(limit) is not int or not 1 <= limit <= 64:
            raise LibraryError("invalid_page")
        presentation = value.get("presentation", False)
        if type(presentation) is not bool:
            raise LibraryError("invalid_page")
        result.update(
            limit=limit,
            presentation=presentation,
            cursor=wire._cursor(
                value.get("cursor"),
                (
                    "catalog-categories",
                    "catalog-items",
                    "catalog-items-recent",
                    "catalog-user-categories",
                    "catalog-user-items",
                    "catalog-user-items-recent",
                ),
            ),
        )
        for key in ("users_only",) + (
            ("include_details", "recent", "backwards") if op == "items" else ()
        ):
            default = value.get("trashed", False) if key == "include_details" else False
            if type(value.get(key, default)) is not bool:
                raise LibraryError("invalid_page")
            result[key] = value.get(key, default)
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
    if op.startswith("physical_board_import_"):
        if access.actor.controller:
            raise LibraryError("connected_unauthorized")
        return PhysicalImportRequest(access, request | {"op": op})
    if op.startswith("native_board_edit_"):
        if (
            op != "native_board_edit_original"
            and evaluate(access.principal, "ManageDevices", Resource("SharedSettings")) != "Allowed"
        ):
            raise LibraryError("connected_unauthorized")
        return NativeBoardEditRequest(access, request | {"op": op})
    if op in {"targets", "targets_activate", "target_current"}:
        return TargetRequest(access, request | {"op": op})
    if op in {
        "rotation_execution",
        "rotation_history",
        "rotation_history_get",
        "rotation_deliveries",
        "rotation_history_mixed",
        "rotation_history_hide",
    } or op.startswith("rotation_publish_"):
        return RotationPublicationRequest(access, request | {"op": op})
    if op.startswith("merge_"):
        return MergeRequest(access, request | {"op": op})
    if op in {"history_list", "history_get"}:
        return HistoryRequest(access, request | {"op": op})
    if op in {"publish_prepare", "publish_execute", "publish_original"}:
        return PublicationRequest(access, request | {"op": op})
    if op.startswith("board_settings"):
        return BoardSettingsRequest(access, request | {"op": op})
    if op in {
        "schedule_rotation_change",
        "schedule_rotation_get",
        "schedules",
        "schedule_initialize",
        "schedule_get",
        "schedule_change",
        "schedule_original",
        "schedule_reauthorize",
        "schedule_retime",
    }:
        return ScheduleRequest(access, request | {"op": op})
    if op in {"policy_watch", "client_version"} or op.startswith(("computer_", "customization_")):
        if (op == "client_version" or op.startswith("customization_")) and access.actor.controller:
            raise LibraryError("connected_unauthorized")
        if (
            op not in {"policy_watch", "client_version"}
            and not op.startswith("customization_")
            and not access.actor.controller
        ):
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
            ASSISTANT_ACTOR if actor.controller else actor.client,
            action,
            request["token"].nonce,
        ):
            result = outcome(repository.execute(access, **request, before_commit=fence.claim))
    elif op == "reconcile":
        result = outcome(repository.reconcile(access, **request))
    else:
        result = repository.query(access, request | {"op": op})
    if op in {"get", "items"}:
        from .connected_customization import decorate

        decorate(result, authority.store.read())
    if actor.controller and op in {"rotation_items", "rotation_get", "rotation_metadata"}:
        from .connected_customization import decorate_rotation_deletions

        decorate_rotation_deletions(
            result,
            authority.store.read(),
            (attribution.snapshot() or ()) if attribution is not None else (),
            request["collection"],
        )
    return json.dumps(dict(version=2, result=result), ensure_ascii=True, separators=(",", ":"))
