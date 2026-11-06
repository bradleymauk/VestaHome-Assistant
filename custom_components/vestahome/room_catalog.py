"""Bounded room/floor presentation metadata, never portable board ownership."""

import hashlib
import json
import re
import unicodedata

from .domain.board_settings import BoardSettingsError, identity
from .domain.library import LibraryError
from .library_receipts import REQUEST_BYTES


def _label(value):
    if (
        type(value) is not str
        or not value.strip()
        or len(value) > 256
        or any(unicodedata.category(char) in ("Cc", "Cs") for char in value)
        or len(value.encode("utf-16-le")) > 512
    ):
        raise LibraryError("shared_board_registry_changed")
    return value


def _icon(value):
    if value is not None and (
        type(value) is not str
        or len(value) > 128
        or re.fullmatch(r"[a-z0-9_-]+:[a-z0-9_-]+", value) is None
    ):
        raise LibraryError("shared_board_registry_changed")
    return value


def room_catalog(value, collection):
    """Copy a complete registry projection; refuse malformed/oversized metadata."""
    if type(value) is not dict or set(value) != {"floors", "rooms"}:
        raise LibraryError("shared_board_registry_changed")
    floors, rooms = value["floors"], value["rooms"]
    if (
        type(floors) is not list
        or type(rooms) is not list
        or len(floors) > 256
        or len(rooms) > 1024
    ):
        raise LibraryError("shared_board_registry_changed")
    result = dict(format=1, collection=collection, floors=[], rooms=[])
    ids = set()
    try:
        for row in floors:
            if type(row) is not dict or set(row) != {"id", "name", "icon", "level"}:
                raise LibraryError("shared_board_registry_changed")
            key = identity(row["id"])
            if (
                key in ids
                or row["level"] is not None
                and (type(row["level"]) is not int or not -(2**31) <= row["level"] < 2**31)
            ):
                raise LibraryError("shared_board_registry_changed")
            ids.add(key)
            result["floors"].append(
                dict(id=key, name=_label(row["name"]), icon=_icon(row["icon"]), level=row["level"])
            )
        room_ids = set()
        for row in rooms:
            if type(row) is not dict or set(row) != {"id", "name", "floor", "icon"}:
                raise LibraryError("shared_board_registry_changed")
            key = identity(row["id"])
            if (
                key in room_ids
                or row["floor"] is not None
                and (type(row["floor"]) is not str or row["floor"] not in ids)
            ):
                raise LibraryError("shared_board_registry_changed")
            room_ids.add(key)
            result["rooms"].append(
                dict(id=key, name=_label(row["name"]), floor=row["floor"], icon=_icon(row["icon"]))
            )
    except BoardSettingsError:
        raise LibraryError("shared_board_registry_changed") from None
    digest = json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
    result["revision"] = hashlib.sha256(digest).hexdigest()
    if (
        len(json.dumps(dict(version=2, result=result), separators=(",", ":")).encode())
        > REQUEST_BYTES
    ):
        raise LibraryError("shared_board_registry_changed")
    return result
