"""Private bounded Library requests, parsed/serialized only on the SQL worker.

This is an installation-local UI adapter, not a shared sync or database schema.
All 64-bit counters use canonical decimal strings so JavaScript cannot round them.
"""

import json
import re

from .domain.library import LibraryError, _identity
from .domain.library_mutations import MAX_RECOVERY_SELECTION
from .domain.message import LogicalMessage, MessageFormatError
from .library_pages import PageCursor
from .library_receipts import ORDER_IDS, REQUEST_BYTES, OperationToken

MUTATIONS = {
    "set_tags": ({"identity", "revision", "tags"}, set()),
    "create": ({"name", "category_id", "message"}, set()),
    "overwrite": ({"identity", "revision", "message"}, set()),
    "rename": ({"identity", "revision", "name"}, set()),
    "move": ({"identity", "revision", "category_id"}, set()),
    "edit": ({"identity", "revision", "name", "category_id"}, set()),
    "move_to_new_category": ({"identity", "revision", "name"}, set()),
    "delete": ({"identity", "revision"}, set()),
    "delete_selected": ({"identities", "generation"}, set()),
    "restore": ({"identity", "revision"}, set()),
    "restore_selected": ({"identities", "generation"}, set()),
    "purge_selected": ({"identities", "generation"}, set()),
    "purge": ({"identity", "revision"}, set()),
    "add_category": ({"name"}, set()),
    "rename_category": ({"identity", "revision", "name"}, set()),
    "delete_category": ({"identity", "revision", "generation"}, {"disposition"}),
    "reorder_categories": ({"identities", "generation"}, set()),
    "reorder_items": ({"category_id", "identities", "generation"}, set()),
}


def fields(value, required, optional=()):
    if (
        type(value) is not dict
        or not required <= value.keys()
        or value.keys() - required - set(optional)
    ):
        raise LibraryError("invalid_library_request")
    return value


def counter(value, *, positive=False):
    if type(value) is not str or re.fullmatch(r"0|[1-9][0-9]{0,18}", value) is None:
        raise LibraryError("invalid_library_request")
    result = int(value)
    if result > 2**63 - 1 or (positive and result == 0):
        raise LibraryError("invalid_library_request")
    return result


def token(value):
    fields(value, {"collection_id", "sequence", "nonce"})
    return OperationToken(
        _identity(value["collection_id"]),
        counter(value["sequence"], positive=True),
        _identity(value["nonce"]),
    )


def _cursor(value, scopes, *, product=None):
    if value is None:
        return None
    fields(value, {"collection_id", "generation", "scope", "position", "identity"})
    scope = value["scope"]
    if (
        type(scope) is not list
        or len(scope) != (4 if product is not None else 3)
        or (product is not None and scope[3] != product)
        or scope[0] not in scopes
        or type(scope[2]) is not bool
    ):
        raise LibraryError("invalid_page_cursor")
    if scope[1] is not None:
        _identity(scope[1])
    return PageCursor(
        _identity(value["collection_id"]),
        counter(value["generation"]),
        tuple(scope),
        counter(value["position"]),
        _identity(value["identity"]),
    )


def _pairs(pairs):
    value = {}
    for key, part in pairs:
        if key in value:
            raise LibraryError("invalid_library_request")
        value[key] = part
    return value


def _constant(_value):
    raise LibraryError("invalid_library_request")


def parse(payload):
    """Reject malformed/duplicate/oversized data before opening a transaction."""
    if type(payload) is not str or not 1 <= len(payload) <= REQUEST_BYTES:
        raise LibraryError("invalid_library_request")
    try:
        if len(payload.encode("utf-8")) > REQUEST_BYTES:
            raise LibraryError("operation_too_large")
        return json.loads(payload, object_pairs_hook=_pairs, parse_constant=_constant)
    except (ValueError, UnicodeError, RecursionError) as error:
        if isinstance(error, LibraryError):
            raise
        raise LibraryError("invalid_library_request") from None


DIRECT_EDITS = frozenset({"rename", "move", "edit", "rotation_rename", "rotation_move"})


def connected_mutation(value, read_arguments, *, note=False):
    """Read the common v2 reservation/commit envelope before product command admission."""
    op = value["op"]
    required = {"version", "op", "command", "arguments", "generation", "collection"}
    if note:
        required.add("product")
    optional = {"rejections"}
    if op == "direct":
        if type(value.get("command")) is not str or value["command"] not in DIRECT_EDITS:
            raise LibraryError("invalid_operation")
        required |= {"nonce", "policy_revision"}
        optional.add("delta")
    elif op == "execute":
        required |= {"token", "confirmed"}
        command = value["command"]
        if (
            not note
            or command
            in ("rename", "move", "edit", "delete_selected", "restore_selected", "purge_selected")
            or str(command).startswith("rotation_")
        ):
            optional.add("delta")
    else:
        optional.add("policy_revision")
    fields(value, required, optional)
    command = value["command"]
    level = value.get("rejections", 0)
    if "rejections" in value and (type(level) is not int or level not in (1, 2)):
        raise LibraryError("invalid_operation")
    arguments_value = value["arguments"]
    selection_revisions = None
    if (
        command in ("delete_selected", "restore_selected", "purge_selected")
        and type(arguments_value) is dict
        and "revisions" in arguments_value
    ):
        arguments_value = arguments_value.copy()
        selection_revisions = arguments_value.pop("revisions")
        if (
            type(selection_revisions) is not list
            or not 1 <= len(selection_revisions) <= MAX_RECOVERY_SELECTION
        ):
            raise LibraryError("invalid_library_request")
        selection_revisions = tuple(
            counter(revision, positive=True) for revision in selection_revisions
        )
    if type(command) is str and command.startswith("rotation_"):
        from .rotation_commands import arguments as rotation_arguments

        arguments_value = rotation_arguments(
            command, arguments_value, product="Note" if note else "Flagship"
        )
    else:
        arguments_value = read_arguments(command, arguments_value)
    if selection_revisions is not None:
        identities = arguments_value["identities"]
        if len(identities) != len(selection_revisions) or len(set(identities)) != len(identities):
            raise LibraryError("invalid_library_request")
        arguments_value["revisions"] = selection_revisions
    result = dict(
        op=op,
        command=command,
        arguments=arguments_value,
        generation=counter(value["generation"]),
        collection=_identity(value["collection"]),
    )
    if note:
        result["product"] = "Note"
    if level:
        result["rejections"] = level
    if "policy_revision" in value:
        result["policy_revision"] = counter(value["policy_revision"])
    if op == "direct":
        result["nonce"] = _identity(value["nonce"])
        result["token"] = None
    elif op == "execute":
        if type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_operation")
        result.update(token=token(value["token"]), confirmed=value["confirmed"])
    if "delta" in value:
        if type(value["delta"]) is not int or value["delta"] != 1:
            raise LibraryError("invalid_operation")
        result["delta"] = 1
    return result


def arguments(command, value):
    if command == "set_tags":
        from .domain.hashtags import HashtagSet

        fields(value, {"identity", "revision", "tags"})
        return dict(
            identity=_identity(value["identity"]),
            revision=counter(value["revision"], positive=True),
            tags=HashtagSet(value["tags"]),
        )
    return _arguments(command, value, MUTATIONS)


def _arguments(command, value, mutations, *, frame_reader=LogicalMessage.from_json):
    if type(command) is not str or command not in mutations:
        raise LibraryError("invalid_operation")
    fields(value, *mutations[command])
    if command in ("restore_selected", "purge_selected", "delete_selected") and (
        type(value["identities"]) is not list
        or not 1 <= len(value["identities"]) <= MAX_RECOVERY_SELECTION
    ):
        raise LibraryError(
            {
                "restore_selected": "invalid_recovery_selection",
                "purge_selected": "invalid_deleted_selection",
                "delete_selected": "invalid_saved_selection",
            }[command]
        )
    result = {}
    for key, part in value.items():
        if key in ("identity", "category_id"):
            part = _identity(part)
        elif key in ("revision", "generation"):
            part = counter(part, positive=key == "revision")
        elif key == "identities":
            if type(part) is not list or len(part) > ORDER_IDS:
                raise LibraryError("operation_too_large")
            part = tuple(_identity(identity) for identity in part)
        elif key == "message":
            try:
                part = frame_reader(json.dumps(part, ensure_ascii=False))
            except MessageFormatError, ValueError, UnicodeError, RecursionError:
                raise LibraryError("invalid_message") from None
        elif type(part) is not str or len(part) > 320:
            raise LibraryError("invalid_library_request")
        result[key] = part
    return result


def item(value):
    if value is None:
        return None
    return {
        "id": value.id,
        "name": value.name,
        "category_id": value.category_id,
        "revision": str(value.revision),
        "message": json.loads(value.message.to_json()),
        "captured_utc": value.captured_utc,
        "trashed": value.trashed,
        "deleted_utc": value.deleted_utc,
        "deleted_category_name": value.deleted_category_name,
        "device_type": value.device_type,
    }


def committed(value):
    if value is None:
        return {"status": "pending"}
    return {
        "status": "committed",
        "generation": str(value.generation),
        "references": [
            {"id": identity, "revision": str(revision)} for identity, revision in value.references
        ],
        "affected": str(value.affected) if value.affected is not None else None,
    }


def page_cursor(value):
    """Serialize one bounded, collection/query/generation-bound keyset anchor."""
    if value is None:
        return None
    return {
        "collection_id": value.collection_id,
        "generation": str(value.generation),
        "scope": list(value.scope),
        "position": str(value.position),
        "identity": value.identity,
    }


def page(value):
    return {
        "generation": str(value.generation),
        "entries": [
            {
                "id": entry.id,
                "name": entry.name,
                "revision": str(entry.revision),
                "category_id": entry.category_id,
                **summary_details(entry),
                **(
                    {
                        "active_count": str(entry.active_count),
                        "deleted_count": str(entry.deleted_count),
                    }
                    if entry.active_count is not None
                    else {}
                ),
            }
            for entry in value.entries
        ],
        "next_cursor": page_cursor(value.next_cursor),
        "previous_cursor": page_cursor(value.previous_cursor),
        **(
            {
                "counts": {
                    name: str(getattr(value.counts, name))
                    for name in ("active", "deleted", "saved_active", "saved_deleted")
                }
            }
            if value.counts is not None
            else {}
        ),
    }


def summary_details(entry):
    """Optional bounded Saved/Deleted metadata, never a board payload."""
    return {
        **({"captured_utc": entry.captured_utc} if entry.captured_utc is not None else {}),
        **({"category_name": entry.category_name} if entry.category_name is not None else {}),
        **({"deleted_utc": entry.deleted_utc} if entry.deleted_utc is not None else {}),
    }
