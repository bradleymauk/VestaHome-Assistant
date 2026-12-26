"""Strict version-one owned import shape on the admitted version-two carrier."""

from datetime import datetime

from . import library_wire as wire
from .domain.library import LibraryError, _identity
from .domain.library_names import normalize_name
from .domain.message import LogicalMessage, NoteMessage
from .domain.publication_content import PublicationContentError, decode


def board_frame(entry):
    """A merge carries a single typed frame, never a Rotation or inferred geometry."""
    try:
        frame = decode(entry["message"])
    except PublicationContentError:
        raise LibraryError("invalid_operation") from None
    if not isinstance(frame, (LogicalMessage, NoteMessage)):
        raise LibraryError("invalid_operation")
    return frame


def _parse_origins(value):
    wire.fields(value, {"version", "op", "collection", "source", "entries"})
    _identity(value["collection"])
    _identity(value["source"])
    entries = value["entries"]
    if type(entries) is not list or not 2 <= len(entries) <= 8:
        raise LibraryError("invalid_operation")
    keys = set()
    history = None
    for entry in entries:
        wire.fields(entry, {"kind", "identity", "format"})
        kind, identity, format_version = entry["kind"], entry["identity"], entry["format"]
        _identity(identity)
        if type(format_version) is not int or not (
            (format_version == 1 and kind in ("category", "board", "catalog", "history"))
            or (
                format_version == 2
                and kind in ("board", "rotation", "rotation_category", "rotation_retired")
            )
        ):
            raise LibraryError("invalid_operation")
        if history is not None and history != (kind == "history"):
            raise LibraryError("invalid_operation")
        history = kind == "history"
        key = (kind, identity, format_version)
        if key in keys:
            raise LibraryError("invalid_operation")
        keys.add(key)
    return dict(value)


def parse(value):
    op = value["op"]
    if op == "merge_origins":
        return _parse_origins(value)
    if op.startswith("merge_metadata_"):
        from .owned_merge_metadata_wire import parse as metadata_parse

        return metadata_parse(value)
    common = {"version", "op", "collection"}
    fields = (
        common if op in {"merge_capabilities", "merge_schedule_prepare"} else common | {"source"}
    )
    if op in {"merge_original", "merge_resolve"}:
        fields |= {"operation", "kind", "identity"}
    elif op in {"merge_origin", "merge_apply"}:
        fields |= {"kind", "identity"}
        if op == "merge_apply":
            fields |= {"operation", "entry"}
    elif op not in {"merge_capabilities", "merge_schedule_prepare"}:
        raise LibraryError("invalid_operation")
    wire.fields(value, fields)
    result = dict(value)
    for key in ("collection", "source", "identity", "operation"):
        if key in result:
            _identity(result[key])
    if "kind" in result and result["kind"] not in {
        "board",
        "history",
        "category",
        "catalog",
        "schedule",
    }:
        raise LibraryError("invalid_operation")
    if op == "merge_apply":
        entry = result["entry"]
        if result["kind"] == "schedule":
            from .owned_merge_schedule_wire import validate

            validate(entry, result["operation"], rotation=False)
            return result
        if result["kind"] == "category":
            wire.fields(entry, {"name"})
            normalize_name(entry["name"])
            return result
        if result["kind"] == "catalog":
            wire.fields(entry, {"name", "category", "deleted", "purged", "deleted_utc"})
            normalize_name(entry["name"])
            normalize_name(entry["category"])
            if (
                type(entry["deleted"]) is not bool
                or type(entry["purged"]) is not bool
                or entry["purged"]
                and not entry["deleted"]
            ):
                raise LibraryError("invalid_operation")
            stamp = entry["deleted_utc"]
            if stamp is not None:
                from .library_records import _timestamp

                _timestamp(stamp)
            return result
        wire.fields(
            entry,
            {
                "name",
                "category",
                "category_origin",
                "captured_utc",
                "deleted",
                "deleted_utc",
                "creator",
                "message",
            },
        )
        normalize_name(entry["name"])
        normalize_name(entry["category"])
        if entry["category_origin"] is not None:
            _identity(entry["category_origin"])
        if type(entry["deleted"]) is not bool or entry["creator"] not in {"self", "unknown"}:
            raise LibraryError("invalid_operation")
        if result["kind"] == "history" and entry["deleted"]:
            raise LibraryError("invalid_operation")
        for field in ("captured_utc", "deleted_utc"):
            text = entry[field]
            if text is None and field == "deleted_utc":
                continue
            if type(text) is not str or len(text) > 40 or not text.endswith("Z"):
                raise LibraryError("invalid_operation")
            try:
                datetime.fromisoformat(text)
            except ValueError:
                raise LibraryError("invalid_operation") from None
        board_frame(entry)
    return result
