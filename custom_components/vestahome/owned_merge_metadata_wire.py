"""Separate metadata merge format; the strict version-one carrier is unchanged."""

import json

from . import library_wire as wire
from .domain.hashtags import HashtagSet
from .domain.library import LibraryError, _identity
from .domain.library_names import normalize_name
from .domain.saved_rotation import SavedRotation

KINDS = frozenset({"board", "rotation", "rotation_category", "rotation_retired", "schedule"})


def parse(value):
    try:
        return _parse(value)
    except LibraryError:
        raise
    except ValueError, TypeError, KeyError, OverflowError, RecursionError:
        raise LibraryError("invalid_operation") from None


def _parse(value):
    op = value["op"]
    fields = {"version", "op", "collection", "source", "kind", "identity"}
    if op == "merge_metadata_apply":
        fields |= {"operation", "entry"}
    elif op in {"merge_metadata_original", "merge_metadata_resolve"}:
        fields.add("operation")
    elif op != "merge_metadata_origin":
        raise LibraryError("invalid_operation")
    wire.fields(value, fields)
    for field in ("collection", "source", "identity", "operation"):
        if field in value:
            _identity(value[field])
    if value["kind"] not in KINDS:
        raise LibraryError("invalid_operation")
    if op != "merge_metadata_apply":
        return dict(value)
    entry, kind = value["entry"], value["kind"]
    if len(json.dumps(entry, ensure_ascii=True).encode()) > 240 * 1024:
        raise LibraryError("operation_too_large")
    if kind == "schedule":
        from .owned_merge_schedule_wire import validate

        validate(entry, value["operation"], rotation=True)
    elif kind == "board":
        from .owned_merge_wire import parse as legacy_parse

        if type(entry) is not dict or "tags" not in entry:
            raise LibraryError("invalid_operation")
        HashtagSet(entry["tags"])
        legacy_parse(
            value
            | {
                "op": "merge_apply",
                "entry": {key: part for key, part in entry.items() if key != "tags"},
            }
        )
    elif kind == "rotation":
        rotation = SavedRotation.from_json(json.dumps(entry), product=None)
        if rotation.id != value["identity"] or rotation.owner_group is not None:
            raise LibraryError("invalid_operation")
    elif kind == "rotation_category":
        wire.fields(entry, {"name", "parent"})
        normalize_name(entry["name"])
        _identity(entry["parent"])
    else:
        wire.fields(entry, {"name"})
        if entry["name"] != "rotation":
            raise LibraryError("invalid_operation")
    return dict(value)
