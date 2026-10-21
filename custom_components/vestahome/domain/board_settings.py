"""Bounded board-presentation preferences, independent of HA and persistence."""

import json
import re
from dataclasses import dataclass

MAX_BOARDS = 256
MAX_PROFILES = 1024
MAX_REVISION = 2**63 - 1


def parse_request(raw):
    """The private JSON string retains duplicate-member rejection after HA framing."""
    if type(raw) is not str or len(raw) > 256 * 1024:
        raise BoardSettingsError("invalid_board_settings")

    def pairs(rows):
        result = {}
        for key, value in rows:
            if key in result:
                raise BoardSettingsError("invalid_board_settings")
            result[key] = value
        return result

    try:
        return json.loads(raw, object_pairs_hook=pairs)
    except ValueError, RecursionError:
        raise BoardSettingsError("invalid_board_settings") from None


class BoardSettingsError(Exception):
    """Constant, payload-free settings failure."""

    def __init__(self, code="settings_unavailable"):
        self.code = code
        super().__init__(code)


def identity(value):
    """Admit an HA-local config-entry reference, not a hardware/sync identity."""
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value) is None:
        raise BoardSettingsError("invalid_board_settings")
    return value


def revision(value):
    """Avoid JavaScript precision loss and noncanonical revision aliases."""
    if (
        type(value) is not str
        or re.fullmatch(r"0|[1-9][0-9]{0,18}", value) is None
        or int(value) > MAX_REVISION
    ):
        raise BoardSettingsError("invalid_board_settings")
    return int(value)


def appearances(value):
    """Validate a bounded exact set without silently deduplicating entries."""
    if type(value) is not list or len(value) > MAX_PROFILES:
        raise BoardSettingsError("invalid_board_settings")
    result = {}
    for row in value:
        if type(row) is not dict or set(row) != {"entry_id", "appearance"}:
            raise BoardSettingsError("invalid_board_settings")
        key = identity(row["entry_id"])
        if (
            key in result
            or type(row["appearance"]) is not str
            or row["appearance"] not in ("Black", "White")
        ):
            raise BoardSettingsError("invalid_board_settings")
        result[key] = row["appearance"]
    return tuple(sorted(result.items()))


@dataclass(frozen=True)
class BoardSettings:
    """One coherent generation; removed-board references remain recoverable."""

    revision: int = 0
    profiles: tuple[tuple[str, str], ...] = ()
    preferred: str | None = None

    @classmethod
    def from_document(cls, value):
        """Unknown schemas/fields are errors, never first-run defaults."""
        if (
            type(value) is not dict
            or set(value) != {"version", "revision", "appearances", "preferred_entry_id"}
            or type(value["version"]) is not int
            or value["version"] != 1
        ):
            raise BoardSettingsError("invalid_board_settings")
        preferred = value["preferred_entry_id"]
        if preferred is not None:
            identity(preferred)
        profiles = appearances(value["appearances"])
        if preferred is not None and preferred not in dict(profiles):
            raise BoardSettingsError("invalid_board_settings")
        return cls(revision(value["revision"]), profiles, preferred)

    def document(self):
        return {
            "version": 1,
            "revision": str(self.revision),
            "appearances": [{"entry_id": key, "appearance": value} for key, value in self.profiles],
            "preferred_entry_id": self.preferred,
        }

    def edit(self, request, configured):
        """Validate the whole draft before replacing any preference."""
        if type(request) is not dict or set(request) != {
            "revision",
            "appearances",
            "preferred_entry_id",
        }:
            raise BoardSettingsError("invalid_board_settings")
        if revision(request["revision"]) != self.revision:
            raise BoardSettingsError("stale_board_settings")
        known = {identity(key) for key in configured}
        incoming = dict(appearances(request["appearances"]))
        if len(known) > MAX_BOARDS or set(incoming) != known:
            raise BoardSettingsError("board_settings_changed")
        preferred = request["preferred_entry_id"]
        if preferred is not None:
            identity(preferred)
            if preferred not in known and preferred != self.preferred:
                raise BoardSettingsError("board_settings_changed")
        merged = dict(self.profiles) | incoming
        if len(merged) > MAX_PROFILES:
            raise BoardSettingsError("board_settings_limit")
        profiles = tuple(sorted(merged.items()))
        if profiles == self.profiles and preferred == self.preferred:
            return self
        if self.revision == MAX_REVISION:
            raise BoardSettingsError("board_settings_limit")
        return BoardSettings(self.revision + 1, profiles, preferred)
