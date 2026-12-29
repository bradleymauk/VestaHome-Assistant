"""Strict version-two owned Library boundary; actor/role are never request fields."""

import json
from dataclasses import dataclass

from . import library_catalog_wire as catalog_wire
from . import library_wire as wire
from .attribution_store import attributed
from .connected_library_authority import AccessContext
from .connected_library_repository import VERIFIED_REJECTIONS, DirectRejection
from .domain.connected_access import Resource, evaluate
from .domain.library import LibraryError, _identity
from .domain.library_names import normalize_name
from .gateway_approvals import ApprovalError
from .library_pages import PAGE_SIZE
from .publication_author import ASSISTANT_ACTOR
from .rotation_publication import RotationPublicationRequest

MAX_BYTES = 256 * 1024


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


@dataclass(frozen=True, slots=True, repr=False)
class LibraryRequestEnvelope:
    value: dict
    text: str


def decode_request(text):
    value = wire.parse(text)
    if type(value) is not dict or type(value.get("version")) is not int or value["version"] != 2:
        raise LibraryError("unsupported_connected_library")
    return LibraryRequestEnvelope(value, text)


def recognize_request(payload):
    if type(payload) is not bytes or not 1 <= len(payload) <= wire.REQUEST_BYTES:
        return None
    try:
        envelope = decode_request(payload.decode("utf-8"))
    except ValueError, UnicodeError:
        return None
    return envelope if "op" in envelope.value else None


def is_gateway_preview_request(payload):
    envelope = recognize_request(payload)
    return envelope is not None and permits_gateway_preview(envelope)


def permits_gateway_preview(envelope):
    """Admit only bounded, read-only content requests to the preview slot."""
    value = envelope.value
    if type(value.get("op")) is not str:
        return False
    if value["op"] in {"schedule_get", "schedule_rotation_get"}:
        try:
            parse(envelope)
        except LibraryError:
            return False
        return True
    if value["op"] == "get":
        if value.get("product") == "Note":
            return set(value) == {"version", "product", "op", "identity"}
        if (
            set(value) != {"version", "op", "identity", "presentation"}
            or value["presentation"] is not True
        ):
            return False
        try:
            parse(envelope)
        except LibraryError:
            return False
        return True
    if value["op"] == "get_boards":
        if value.get("presentation") is not True:
            return False
        identities = value.get("identities")
        if type(identities) is not list or not 1 <= len(identities) <= 4:
            return False
        try:
            parse(envelope)
        except LibraryError:
            return False
        return True
    return value["op"] in {"rotation_get", "rotation_get_batch"}


def arguments(command, value, *, note=False):
    read = catalog_wire.arguments
    if note:
        from .connected_library_product_reads import note_board_arguments

        read = note_board_arguments
    if command == "set_tags":
        return wire.arguments(command, value)
    if command == "overwrite" and type(value) is dict and "transfer_ownership" in value:
        return overwrite_arguments(value, read)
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
        # Create defaults to public before receipt matching. Omitted Copy inherits.
        result = read(command, {key: part for key, part in value.items() if key != "private"})
        result["private"] = False
    else:
        return read(command, value)
    if "private" in value:
        if type(value["private"]) is not bool:
            raise LibraryError("invalid_operation")
        result["private"] = value["private"]
    return result


def overwrite_arguments(value, read):
    """Read the common transfer intent using the product's exact frame parser."""
    if value["transfer_ownership"] is not True:
        raise LibraryError("invalid_operation")
    result = read(
        "overwrite", {key: part for key, part in value.items() if key != "transfer_ownership"}
    )
    return result | {"transfer_ownership": True}


def parse(payload):
    envelope = payload if type(payload) is LibraryRequestEnvelope else decode_request(payload)
    # Semantic parsing may remove envelope fields. The scheduler observes the
    # original data while the retained worker validates the operation.
    value = envelope.value.copy()
    op = value.get("op")
    if type(op) is not str:
        raise LibraryError("invalid_operation")
    note_board = value.get("product") == "Note" and op in {
        "categories",
        "items",
        "get",
        "get_original_variant",
        "get_boards",
        "find_name",
        "prepare",
        "execute",
        "reconcile",
        "direct",
        "reconcile_direct",
    }
    result = dict(op=op)
    product_field = {"product"} if note_board else set()
    if note_board:
        result["product"] = "Note"
    if op.startswith("physical_board_import_"):
        if len(envelope.text.encode("utf-8")) > 16384:
            raise LibraryError("invalid_library_request")
        from .physical_import_wire import parse as physical_parse

        return physical_parse(value)
    if op.startswith("native_board_edit_"):
        from .native_board_edit_wire import parse as native_parse

        return native_parse(value)
    if op in {"schedule_rotation_change", "schedule_rotation_get"}:
        from .rotation_schedule_wire import parse as parse_rotation_schedule

        return parse_rotation_schedule(value)
    if op == "schedule_privacy_review":
        wire.fields(value, {"version", "op", "collection", "product", "source_kind", "source_id"})
        if value["product"] not in ("Flagship", "Note") or value["source_kind"] not in (
            "board",
            "rotation",
        ):
            raise LibraryError("invalid_operation")
        return dict(
            op=op,
            collection=_identity(value["collection"]),
            product=value["product"],
            source_kind=value["source_kind"],
            source_id=_identity(value["source_id"]),
        )
    if op.startswith("metadata_"):
        from .library_tag_queries import parse as parse_metadata

        return parse_metadata(value)

    if op in {"targets", "targets_activate", "target_current", "target_observed"}:
        current = op in {"target_current", "target_observed"}
        recovering = op == "target_current" and ("operation" in value or "permit" in value)
        wire.fields(
            value,
            {"version", "op", "collection"}
            | ({"target"} if current else set())
            | ({"operation", "permit"} if recovering else set())
            | ({"format"} if op == "targets" and "format" in value else set()),
        )
        result = dict(op=op, collection=_identity(value["collection"]))
        if op == "targets" and "format" in value:
            if type(value["format"]) is not int or value["format"] != 2:
                raise LibraryError("invalid_library_request")
            result["format"] = 2
        if current:
            result["target"] = _identity(value["target"])
        if recovering:
            from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID

            if result["target"] != VIRTUAL_NOTE_PLAYBACK_TARGET_ID:
                raise LibraryError("invalid_library_request")
            result.update(
                operation=_identity(value["operation"]), permit=_identity(value["permit"])
            )
        return result
    if op in {
        "rotation_execution",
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

        return merge_parse(value)
    if op in {"history_list", "history_get"}:
        required = {"version", "op", "collection"}
        if op == "history_get":
            required |= {"store_id", "revision", "identity"}
        wire.fields(value, required, {"include_saver", "product"})
        if "product" in value:
            if value["product"] not in ("Flagship", "Note"):
                raise LibraryError("invalid_operation")
            result["product"] = value["product"]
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
    if (
        op
        in {
            "schedules",
            "schedule_get",
            "schedule_change",
            "schedule_original",
            "schedule_retime",
            "schedule_reauthorize",
        }
        and "product" in value
    ):
        if value.pop("product") != "Note":
            raise LibraryError("invalid_operation")
        result["product"] = "Note"
    if op in {"prepare", "execute", "direct"}:
        return wire.connected_mutation(
            value,
            lambda command, fields: arguments(command, fields, note=note_board),
            note=note_board,
        )
    elif op == "reconcile_direct":
        wire.fields(value, {"version", "op", "collection", "generation", "nonce"} | product_field)
        result.update(
            collection=_identity(value["collection"]),
            generation=wire.counter(value["generation"]),
            nonce=_identity(value["nonce"]),
        )
    elif op == "reconcile":
        wire.fields(value, {"version", "op", "token"} | product_field)
        result["token"] = wire.token(value["token"])
    elif op == "library_peer_delta":
        wire.fields(
            value,
            {"version", "op", "collection", "generation", "base_generation", "policy_revision"},
            {"compact_moves", "product", "users_only", "board_metadata", "rotation_metadata"},
        )
        if "compact_moves" in value:
            if type(value["compact_moves"]) is not bool:
                raise LibraryError("invalid_operation")
            result["compact_moves"] = value["compact_moves"]
        if "product" in value:
            if value["product"] != "Note" or result.get("compact_moves") is not True:
                raise LibraryError("invalid_operation")
            result["product"] = "Note"
        if "users_only" in value:
            if result.get("compact_moves") is not True or type(value["users_only"]) is not bool:
                raise LibraryError("invalid_operation")
            result["users_only"] = value["users_only"]
        if "board_metadata" in value:
            if result.get("compact_moves") is not True or value["board_metadata"] is not True:
                raise LibraryError("invalid_operation")
            result["board_metadata"] = True
        if "rotation_metadata" in value:
            if (
                result.get("compact_moves") is not True
                or value["rotation_metadata"] is not True
                or {"users_only", "board_metadata"} & value.keys()
            ):
                raise LibraryError("invalid_operation")
            result["rotation_metadata"] = True
        result["collection"] = _identity(value["collection"])
        for field in ("generation", "base_generation", "policy_revision"):
            result[field] = wire.counter(value[field])
    elif op == "library_metadata":
        wire.fields(value, {"version", "op", "collection", "generation"})
        result.update(
            collection=_identity(value["collection"]), generation=wire.counter(value["generation"])
        )
    elif op == "get_boards":
        wire.fields(
            value,
            {"version", "op", "identities", "generation"} | product_field,
            {"presentation", "frame_format", "metadata_only"},
        )
        identities = value["identities"]
        if type(identities) is not list or not 1 <= len(identities) <= 64:
            raise LibraryError("invalid_operation")
        if "presentation" in value:
            if value["presentation"] is not True or len(identities) > 4:
                raise LibraryError("invalid_operation")
            result["presentation"] = True
        identities = [_identity(identity) for identity in identities]
        if len(set(identities)) != len(identities):
            raise LibraryError("invalid_operation")
        if "metadata_only" in value:
            if value["metadata_only"] is not True or "frame_format" in value:
                raise LibraryError("invalid_operation")
            result["metadata_only"] = True
        if "frame_format" in value:
            if value["frame_format"] not in ("palette-v1", "palette-runs-v1"):
                raise LibraryError("invalid_operation")
            result["frame_format"] = value["frame_format"]
        result.update(identities=identities, generation=wire.counter(value["generation"]))
    elif op in {"get", "get_category", "get_original_variant", "review_original"}:
        required = {"version", "op", "identity"} | (
            {"color"} if op == "get_original_variant" else set()
        )
        presentation = op == "get" and not note_board
        optional = {"presentation"} if presentation else set()
        if op == "get":
            optional.add("expected_revision")
        wire.fields(value, required | product_field, optional)
        result["identity"] = _identity(value["identity"])
        if "expected_revision" in value:
            result["expected_revision"] = wire.counter(value["expected_revision"], positive=True)
        if presentation:
            if type(value.get("presentation", False)) is not bool:
                raise LibraryError("invalid_operation")
            result["presentation"] = value.get("presentation", False)
        if op == "get_original_variant":
            if type(value["color"]) is not str:
                raise LibraryError("invalid_library_request")
            result["color"] = value["color"]
    elif op in {"find_name", "find_original"}:
        wire.fields(
            value,
            {"version", "op", "name"} | product_field,
            {"include_detail"} if op == "find_name" else (),
        )
        result["name"] = normalize_name(value["name"])
        if "include_detail" in value:
            if value["include_detail"] is not True:
                raise LibraryError("invalid_operation")
            result["include_detail"] = True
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
    elif op in {"board_settings_update", "board_settings_original", "board_settings_native"}:
        required = {"version", "op", "collection"}
        if op == "board_settings_native" or op == "board_settings_update" and "entry_id" in value:
            from .domain.board_settings import BoardSettingsError, identity

            required.update({"entry_id", "native_revision"})
            try:
                result["entry_id"] = identity(value.get("entry_id"))
            except BoardSettingsError:
                raise LibraryError("invalid_operation") from None
            result["native_revision"] = wire.counter(value.get("native_revision"))
        result["collection"] = _identity(value.get("collection"))
        if op == "board_settings_native":
            wire.fields(value, required | {"revision", "board"})
            result.update(
                revision=wire.counter(value["revision"], positive=True),
                board=_identity(value["board"]),
            )
        else:
            wire.fields(
                value,
                required
                | {"operation"}
                | ({"revision", "profile", "confirmed"} if op.endswith("update") else set()),
            )
            result["operation"] = _identity(value["operation"])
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
        wire.fields(value, {"version", "op", "app_version"}, {"label", "platform"})
        from .connected_client_platform import platform
        from .connected_client_version import computer_label, version

        try:
            result["app_version"] = version(value["app_version"])
            if "label" in value:
                result["label"] = computer_label(value["label"])
            if "platform" in value:
                result["platform"] = platform(value["platform"])
        except ApprovalError:
            raise LibraryError("invalid_library_request") from None
    elif op == "customization_get":
        wire.fields(value, {"version", "op"})
    elif op == "customization_original":
        wire.fields(value, {"version", "op", "operation"})
        result["operation"] = _identity(value["operation"])
    elif op == "customization_retire":
        wire.fields(value, {"version", "op", "operation", "revision", "fingerprint"})
        result["operation"] = _identity(value["operation"])
        result.update(revision=value["revision"], fingerprint=value["fingerprint"])
    elif op in {"customization_initialize", "customization_update"}:
        from .connected_customization import field_value, profile

        wire.fields(
            value,
            {"version", "op", "operation"}
            | ({"profile"} if op == "customization_initialize" else {"field", "value"}),
            {"base_revision"},
        )
        result["operation"] = _identity(value["operation"])
        if "base_revision" in value:
            result["base_revision"] = value["base_revision"]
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
            {"timing_edits", "snapshot_tag"} if op == "schedules" else set(),
        )
        if "snapshot_tag" in value:
            tag = value["snapshot_tag"]
            if tag is not None and (
                type(tag) is not str
                or len(tag) != 64
                or any(character not in "0123456789abcdef" for character in tag)
            ):
                raise LibraryError("invalid_operation")
            result["snapshot_tag"] = tag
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
        change = schedule_parse(json.dumps(value["change"]), allow_batch=True)
        # Resume renews an existing grant. Neither privacy nor consent can
        # be changed by this action, regardless of which ledger holds it.
        if change["op"] == "resume" and (value["private"] or value["confirmed"]):
            raise LibraryError("invalid_schedule_request")
        if change["op"] not in {
            "create",
            "edit",
            "delete",
            "delete_selected",
            "publish_now",
            "resume",
        }:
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
    elif op == "board_category_counts":
        wire.fields(value, {"version", "op", "collection", "policy_revision"}, {"product"})
        if "product" in value:
            if value["product"] not in ("Flagship", "Note"):
                raise LibraryError("invalid_product")
            result["product"] = value["product"]
        result.update(
            collection=_identity(value["collection"]),
            policy_revision=wire.counter(value["policy_revision"]),
        )
    elif op in {"quiet_hours", "binding", "deleted_originals"}:
        wire.fields(value, {"version", "op"})
    elif op in {"items", "categories"}:
        from .connected_library_product_reads import BoardPageScope

        items = op == "items"
        optional = {"limit", "cursor"}
        if note_board:
            optional.add("include_originals")
        if items:
            optional |= {
                "category_id",
                "trashed",
                "include_details",
                "recent",
                "backwards",
                "include_permissions",
                "include_categories",
                "observation",
            }
        if not note_board:
            optional |= {"presentation", "users_only"}
            if items:
                optional |= {
                    "preview_count",
                    "rotation_sources",
                }
        wire.fields(value, {"version", "op"} | product_field, optional)
        include_originals = value.get("include_originals", False)
        if type(include_originals) is not bool or (
            include_originals and (value.get("trashed", False) or value.get("recent", False))
        ):
            raise LibraryError("invalid_page")
        if include_originals:
            result["include_originals"] = True
        limit = value.get("limit", 32)
        if type(limit) is not int or not 1 <= limit <= PAGE_SIZE:
            raise LibraryError("invalid_page")
        result["limit"] = limit
        keys = () if note_board else ("presentation", "users_only")
        if items:
            keys += (
                "trashed",
                "include_details",
                "recent",
                "backwards",
                "include_permissions",
                "include_categories",
            )
            category = value.get("category_id")
            result["category_id"] = None if category is None else _identity(category)
        for key in keys:
            default = (
                value.get("trashed", False)
                if key == "include_details" and not note_board
                else False
            )
            part = value.get(key, default)
            if type(part) is not bool:
                raise LibraryError("invalid_page")
            result[key] = part
        result["cursor"] = BoardPageScope.from_request(result).parse_cursor(value.get("cursor"))
        if note_board and items:
            if result["include_categories"] and result["cursor"] is not None:
                raise LibraryError("invalid_page")
            if not result["include_categories"]:
                result.pop("include_categories", None)
        if items and "observation" in value:
            observation = value["observation"]
            wire.fields(observation, {"collection", "policy_revision"})
            if not (note_board or result["presentation"]) or not result.get("include_categories"):
                raise LibraryError("invalid_page")
            result["observation"] = dict(
                collection=_identity(observation["collection"]),
                policy_revision=wire.counter(observation["policy_revision"]),
            )
        if items and not note_board:
            presentation = result["presentation"]
            if "preview_count" in value:
                preview_count = value["preview_count"]
                if (
                    type(preview_count) is not int
                    or not 1 <= preview_count <= 4
                    or not presentation
                    or not result["include_categories"]
                    or value.get("trashed", False)
                ):
                    raise LibraryError("invalid_page")
                result["preview_count"] = preview_count
            if "rotation_sources" in value:
                if (
                    value["rotation_sources"] is not True
                    or not result.get("observation")
                    or result["trashed"]
                ):
                    raise LibraryError("invalid_page")
                result["rotation_sources"] = True
            if result["include_permissions"] and not presentation:
                raise LibraryError("invalid_page")
            if result["include_categories"] and not presentation:
                raise LibraryError("invalid_page")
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


def verified_rejection(error, requested, token=None, *, command=None, bound_prepare=False):
    code = error.code
    if code == "protected_name" and command in {"rename", "edit"}:
        code = "duplicate_name"
    if (
        not requested
        or (
            code not in VERIFIED_REJECTIONS
            and not (requested == 2 and bound_prepare and code == "connected_policy_changed")
        )
        or (requested == 1 and code in {"stale_generation", "stale_revision"})
    ):
        raise error
    result = {"rejection": code}
    if token is not None:
        result["token"] = token_data(token)
    return result


def dispatch(repository, authority, actor, payload, fence, attribution=None):
    request = parse(payload)
    op = request.pop("op")
    if request.get("product") == "Note" and op in {
        "prepare",
        "execute",
        "reconcile",
        "direct",
        "reconcile_direct",
    }:
        scope = getattr(repository, "note_scope", None)
        if not callable(scope):
            raise LibraryError("unsupported_connected_library")
        request.pop("product")
        with scope():
            return _dispatch_request(repository, authority, actor, op, request, fence, attribution)
    return _dispatch_request(repository, authority, actor, op, request, fence, attribution)


def _dispatch_request(repository, authority, actor, op, request, fence, attribution):
    if op == "policy":
        from .library_read_timing import current_policy, encode

        return encode(op, current_policy(repository, authority, actor, request | {"op": op}))
    if op == "prepare":
        from .library_read_timing import encode, prepare

        wants_rejections = request.pop("rejections", 0)
        try:
            token, warning = prepare(
                repository, authority, actor, request, before_commit=fence.claim
            )
        except LibraryError as error:
            return encode(
                op,
                verified_rejection(
                    error,
                    wants_rejections,
                    command=request["command"],
                    bound_prepare="policy_revision" in request,
                ),
            )
        return encode(op, dict(token=token_data(token), confirmation_required=warning))
    if op in {"execute", "direct"}:
        return _execute_request(repository, authority, actor, op, request, fence, attribution)
    access = authority.capture(
        actor, restore_review=op in {"computer_restore_review", "computer_status"}
    )
    if (op == "library_metadata" and access.actor.controller) or (
        (op == "board_category_counts" or op == "items" and request.get("preview_count"))
        and not access.actor.controller
    ):
        raise LibraryError("connected_unauthorized")
    if op == "items" and request.get("observation") and not access.actor.controller:
        raise LibraryError("connected_unauthorized")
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
    if op in {"targets", "targets_activate", "target_current", "target_observed"}:
        return TargetRequest(access, request | {"op": op})
    if op in {"rotation_execution", "rotation_deliveries"} or op.startswith("rotation_publish_"):
        return RotationPublicationRequest(access, request | {"op": op})
    if op.startswith("merge_"):
        return MergeRequest(access, request | {"op": op})
    if op in {
        "history_list",
        "history_get",
        "rotation_history_get",
        "rotation_history_mixed",
        "rotation_history_hide",
    }:
        if evaluate(access.principal, "View", Resource("PublishedMessage")) != "Allowed":
            raise LibraryError("connected_unauthorized")
        return HistoryRequest(access, request | {"op": op})
    if op in {"publish_prepare", "publish_execute", "publish_original"}:
        return PublicationRequest(access, request | {"op": op})
    if op.startswith("board_settings"):
        return BoardSettingsRequest(access, request | {"op": op})
    if op in {
        "schedule_privacy_review",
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
    if op == "reconcile_direct":
        result = outcome(repository.reconcile_direct(access, **request, before_commit=fence.claim))
    elif op == "reconcile":
        result = outcome(repository.reconcile(access, **request))
    else:
        from .library_read_timing import query

        product_board_read = request.get("product") == "Note" and op in {
            "categories",
            "items",
            "get",
            "get_boards",
            "find_name",
            "library_peer_delta",
        }
        if product_board_read and not callable(getattr(repository, "note_scope", None)):
            raise LibraryError("unsupported_connected_library")
        read_request = request | {"op": op}
        if op == "get_boards":
            from .connected_board_detail_page import encode_page, encode_palette
            from .connected_customization import decorate

            def encode_board_page(generation, identities, read_entry):
                if request.get("metadata_only"):
                    return encode_page(generation, identities, read_entry, MAX_BYTES)
                profiles = access.verified_roles()
                frame_format = request.get("frame_format")
                allow_runs = frame_format == "palette-runs-v1"

                def projected(identity):
                    entry = read_entry(identity)
                    decorate(entry, profiles)
                    if frame_format is not None:
                        entry["message"] = encode_palette(entry["message"], allow_runs=allow_runs)
                    return entry

                return encode_page(generation, identities, projected, MAX_BYTES, utf8=allow_runs)

            read_request["_encode_board_page"] = encode_board_page
        try:
            result = query(repository, access, read_request)
        except LibraryError as error:
            if (
                op == "get_boards"
                and request.get("presentation")
                and error.code == "stale_generation"
            ):
                from .library_read_timing import encode

                access.check()
                return encode(op, {"status": "stale"})
            if (
                not product_board_read
                or op not in {"items", "categories"}
                or error.code != "stale_page"
            ):
                raise
            access.check()
            result = {"product": "Note", "status": "stale"}
        if op == "get_boards":
            return result
    if op in {
        "get",
        "items",
        "rotation_items",
        "rotation_get",
        "rotation_metadata",
        "rotation_get_batch",
    } and not (op == "items" and request.get("product") == "Note"):
        from .connected_customization import decorate

        entry = (
            result.get("entry")
            if op == "rotation_get" and "preview_revision" in request
            else result
        )
        if entry is not None:
            # A changed role or ownership group retires the whole captured response.
            decorate(entry, access.verified_roles())
    if op == "find_name" and request.get("include_detail") and result["entry"] is not None:
        from .connected_customization import decorate

        decorate(result["entry"], access.verified_roles())
    if (
        op == "library_peer_delta"
        and request.get("rotation_metadata")
        and result["delta"] is not None
        and "rotations" in result["delta"]
    ):
        from .connected_customization import decorate, decorate_rotation_deletions

        rotation_rows = {"entries": result["delta"]["rotations"]}
        role_data = access.verified_roles()
        decorate(rotation_rows, role_data)
        if actor.controller and any(row["trashed"] for row in rotation_rows["entries"]):
            decorate_rotation_deletions(
                rotation_rows,
                role_data,
                (attribution.snapshot() or ()) if attribution is not None else (),
                request["collection"],
            )
    elif (
        op == "library_peer_delta"
        and request.get("product") != "Note"
        and result["delta"] is not None
    ):
        from .connected_customization import decorate

        decorate(result["delta"], access.verified_roles())
    if (
        actor.controller
        and op in {"rotation_items", "rotation_get", "rotation_metadata"}
        and any(entry.get("trashed") is True for entry in result.get("entries", [result]))
    ):
        from .connected_customization import decorate_rotation_deletions

        decorate_rotation_deletions(
            result,
            access.verified_roles(),
            (attribution.snapshot() or ()) if attribution is not None else (),
            request["collection"],
        )
    from .library_read_timing import encode

    response = encode(op, result)
    if (
        op in {"rotation_get", "rotation_get_batch"}
        and request.get("presentation")
        and len(response) > MAX_BYTES
    ):
        # Captured board content stays available; unknown badges are preferable
        # to exceeding the carrier or inventing a saver from the rotation owner.
        preview = result.get("entry") if "preview_revision" in request else result
        for entry in preview.get("entries", [preview]) if preview is not None else ():
            entry["occurrences"] = None
        response = encode(op, result)
    if op == "items" and request.get("include_categories") and len(response) > MAX_BYTES:
        # The board page is unchanged. A null supplement explicitly requests
        # separately paged categories under the caller's normal closing proof.
        result["category_page"] = None
        response = encode(op, result)
    return response


def _execute_request(repository, authority, actor, op, request, fence, attribution):
    from .connected_library_authority import ServerActor
    from .library_read_timing import encode, execute

    if type(actor) is not ServerActor:
        raise LibraryError("connected_unauthorized")
    wants_delta = request.pop("delta", None) == 1
    wants_rejections = request.pop("rejections", 0)
    category_delta = wants_delta and request["command"] in {
        "add_category",
        "rotation_save",
        "rotation_rename",
        "rotation_move",
        "rotation_add_category",
        "rotation_delete",
        "set_privacy",
        "delete",
        "restore",
        "rename",
        "move",
        "edit",
        "purge",
        "set_tags",
        "rename_category",
        "delete_category",
        "rotation_restore",
        "rotation_purge",
        "rotation_purge_selected",
        "purge_selected",
        "rotation_restore_selected",
        "rotation_delete_selected",
        "restore_selected",
        "delete_selected",
        "rotation_set_tags",
        "rotation_update_category",
        "rotation_delete_category",
    }
    action = "create" if request["command"] == "copy" else request["command"]
    with attributed(
        attribution,
        ASSISTANT_ACTOR if actor.controller else actor.client,
        action,
        request["nonce"] if op == "direct" else request["token"].nonce,
    ):
        try:
            committed = execute(
                repository,
                authority,
                actor,
                request,
                before_commit=fence.claim,
                include_category_delta=category_delta,
            )
        except DirectRejection as error:
            if op != "direct" or wants_rejections != 2:
                raise
            return encode(op, dict(rejection=error.code, nonce=request["nonce"]))
        except LibraryError as error:
            if op == "direct":
                raise
            return encode(
                op,
                verified_rejection(
                    error, wants_rejections, request["token"], command=request["command"]
                ),
            )
    receipt, delta = committed if category_delta else (committed, None)
    result = outcome(receipt)
    if wants_delta:
        if delta is None and (not category_delta or request["command"] == "add_category"):
            from .connected_library_delta import project

            delta = project(repository, authority, actor, request, receipt)
        if delta is not None:
            result["delta"] = delta
    response = encode(op, result)
    if (
        op == "execute"
        and request["command"]
        in {
            "restore_selected",
            "rotation_restore_selected",
            "delete_selected",
            "rotation_delete_selected",
        }
        and len(response) > MAX_BYTES
        and "delta" in result
    ):
        if request["command"] == "delete_selected":
            from .connected_library_delta import log_saved_delete_delta_omission

            log_saved_delete_delta_omission("response_limit")
        del result["delta"]
        return encode(op, result)
    return response
