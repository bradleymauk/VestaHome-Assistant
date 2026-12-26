"""Negotiated complete native edits; portable profiles never carry HA Room IDs."""

import re

from . import library_wire as wire
from .domain.board_save import board_name
from .domain.board_settings import BoardSettingsError, identity
from .domain.library import LibraryError, _identity
from .domain.shared_board_profiles import validate_profiles


def parse(value):
    op = value["op"]
    if op.startswith(("native_board_edit_visibility_", "native_board_edit_name_")):
        return target_edit(value)
    if op not in {
        "native_board_edit_review",
        "native_board_edit_commit",
        "native_board_edit_original",
    }:
        raise LibraryError("invalid_operation")
    fields = {"version", "op", "collection", "operation"}
    if op != "native_board_edit_original":
        fields |= {"revision", "profile", "room"}
    if op == "native_board_edit_commit":
        fields.add("review")
    if op == "native_board_edit_review" and "expected_name" in value:
        fields.add("expected_name")
    wire.fields(value, fields)
    result = dict(
        op=op, collection=_identity(value["collection"]), operation=_identity(value["operation"])
    )
    if "profile" in fields:
        try:
            validate_profiles([value["profile"]])
            room = value["room"]
            if "expected_name" in fields:
                if room == "current":
                    raise ValueError
                result["expected_name"] = board_name(value["expected_name"])
            if type(room) is str and room == "current":
                if op != "native_board_edit_review":
                    raise ValueError
            elif room is not None:
                wire.fields(room, {"id", "revision"})
                identity(room["id"])
                if (
                    type(room["revision"]) is not str
                    or re.fullmatch(r"[0-9a-f]{64}", room["revision"]) is None
                ):
                    raise ValueError
        except Exception:
            raise LibraryError("invalid_library_request") from None
        result.update(
            revision=wire.counter(value["revision"], positive=True),
            profile=value["profile"],
            room=room,
        )
    if "review" in fields:
        if (
            type(value["review"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", value["review"]) is None
        ):
            raise LibraryError("invalid_library_request")
        result["review"] = value["review"]
    return result


def target_edit(value):
    op = value["op"]
    field = "name" if op.startswith("native_board_edit_name_") else "visible"
    action = op.removeprefix(
        "native_board_edit_name_" if field == "name" else "native_board_edit_visibility_"
    )
    fields = {"version", "op", "collection", "operation", "target"}
    if action == "commit":
        fields |= {"baseline", field}
    if action not in {"review", "commit", "original"}:
        raise LibraryError("invalid_operation")
    wire.fields(value, fields)
    result = {key: _identity(value[key]) for key in ("collection", "operation", "target")}
    if action == "commit":
        baseline = value["baseline"]
        if (
            (field == "visible" and type(value[field]) is not bool)
            or type(baseline) is not str
            or re.fullmatch(r"[a-f0-9]{64}", baseline) is None
        ):
            raise LibraryError("invalid_library_request")
        try:
            result[field] = board_name(value[field]) if field == "name" else value[field]
        except BoardSettingsError:
            raise LibraryError("invalid_library_request") from None
        result["baseline"] = baseline
    return dict(op=op, **result)
