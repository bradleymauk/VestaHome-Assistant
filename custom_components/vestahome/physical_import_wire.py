"""Narrow approved-computer physical configuration import; no asserted authority."""

import json
import re
from uuid import UUID

from . import library_wire as wire
from .domain.board_provisioning import secret
from .domain.board_settings import identity
from .domain.configuration import normalize_setup_origin
from .domain.library import LibraryError, _identity
from .domain.shared_board_profiles import validate_profiles

OPS = frozenset(
    {
        "physical_board_import_review",
        "physical_board_import_commit",
        "physical_board_import_original",
    }
)
PLACEHOLDER = str(UUID(int=1))


def profile(value):
    if type(value) is not dict:
        raise LibraryError("invalid_library_request")
    product = {"device_type"} if "device_type" in value else set()
    if product and value["device_type"] != "Note":
        raise LibraryError("invalid_library_request")
    wire.fields(
        value,
        {
            "board_id",
            "name",
            "location",
            "endpoint",
            "appearance",
            "special_bit",
            "room",
            "room_selection",
        }
        | product,
    )
    copied = dict(value)
    try:
        copied["endpoint"] = normalize_setup_origin(value["endpoint"])
        validate_profiles(
            [
                dict(
                    board=PLACEHOLDER,
                    device_type=copied.get("device_type", "Flagship"),
                    provider="Local",
                    **{
                        key: part
                        for key, part in copied.items()
                        if key not in {"room", "room_selection", "device_type"}
                    },
                )
            ]
        )
        room = copied["room"]
        if copied["room_selection"] not in {"unresolved", "none", "selected"} or (
            copied["room_selection"] == "selected"
        ) != (room is not None):
            raise ValueError
        if room is not None:
            wire.fields(room, {"id", "revision"})
            identity(room["id"])
            if (
                type(room["revision"]) is not str
                or re.fullmatch(r"[0-9a-f]{64}", room["revision"]) is None
            ):
                raise ValueError
    except Exception:
        raise LibraryError("invalid_library_request") from None
    if copied["name"].casefold() == "playground":
        raise LibraryError("invalid_library_request")
    return copied


def parse(value):
    if len(json.dumps(value, separators=(",", ":")).encode()) > 16384:
        raise LibraryError("invalid_library_request")
    op = value.get("op")
    if op not in OPS:
        raise LibraryError("invalid_operation")
    required = {"version", "op", "collection", "operation"}
    if op != "physical_board_import_original":
        required.add("profile")
    if op == "physical_board_import_commit":
        required |= {"review", "credential"}
    wire.fields(value, required)
    result = dict(
        op=op, collection=_identity(value["collection"]), operation=_identity(value["operation"])
    )
    if "profile" in required:
        result["profile"] = profile(value["profile"])
    if op == "physical_board_import_commit":
        if (
            type(value["review"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", value["review"]) is None
        ):
            raise LibraryError("invalid_library_request")
        result["review"] = value["review"]
        credential = value["credential"]
        if credential is not None:
            wire.fields(credential, {"local_api_key", "enablement_token"})
            try:
                secret(credential["local_api_key"])
                secret(credential["enablement_token"])
                if credential["local_api_key"] is None:
                    raise ValueError
            except Exception:
                raise LibraryError("invalid_library_request") from None
        result["credential"] = credential
    return result
