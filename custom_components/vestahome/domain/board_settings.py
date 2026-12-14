"""Bounded board-presentation preferences, independent of HA and persistence."""

import json
import re
from dataclasses import dataclass, replace

MAX_BOARDS = 256
MAX_PROFILES = 1024
MAX_REVISION = 2**63 - 1
SETTINGS_SCHEMA_VERSION = 2
VIRTUAL_NOTE_STARTUP_ENTRY_ID = "vestahome-virtual-note"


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


def hidden_entries(value):
    """Read the bounded set of targets hidden by the authoritative owner."""
    if type(value) is not list or len(value) > MAX_PROFILES:
        raise BoardSettingsError("invalid_board_settings")
    entries = tuple(sorted(identity(entry) for entry in value))
    if len(set(entries)) != len(entries):
        raise BoardSettingsError("invalid_board_settings")
    return entries


@dataclass(frozen=True)
class BoardSettings:
    """One coherent generation; removed-board references remain recoverable."""

    revision: int = 0
    profiles: tuple[tuple[str, str], ...] = ()
    preferred: str | None = None
    hidden: tuple[str, ...] = ()
    note_startup_revision: int = 0

    def preferred_for(self, note_revision):
        if (
            self.preferred == VIRTUAL_NOTE_STARTUP_ENTRY_ID
            and self.note_startup_revision != note_revision
        ):
            return None
        return self.preferred

    def is_visible(self, entry_id):
        return entry_id not in self.hidden

    def clear_hidden_note_startup(self):
        """Clear only the reviewed virtual Note startup preference on Hide."""
        if self.preferred != VIRTUAL_NOTE_STARTUP_ENTRY_ID:
            return self
        if self.revision == MAX_REVISION:
            raise BoardSettingsError("board_settings_limit")
        return replace(self, revision=self.revision + 1, preferred=None, note_startup_revision=0)

    def select_startup(self, expected_revision, target, *, available, note_revision=None):
        """Change only the startup preference after the host verifies its target."""
        if revision(expected_revision) != self.revision:
            raise BoardSettingsError("stale_board_settings")
        target = identity(target)
        if not self.is_visible(target) or (
            (type(note_revision) is not int or not 0 <= note_revision <= MAX_REVISION)
            if target == VIRTUAL_NOTE_STARTUP_ENTRY_ID
            else target not in available
        ):
            raise BoardSettingsError("board_settings_changed")
        selected_note_revision = note_revision if target == VIRTUAL_NOTE_STARTUP_ENTRY_ID else 0
        if target == self.preferred and selected_note_revision == self.note_startup_revision:
            return self
        if self.revision == MAX_REVISION:
            raise BoardSettingsError("board_settings_limit")
        return replace(
            self,
            revision=self.revision + 1,
            preferred=target,
            note_startup_revision=selected_note_revision,
        )

    @classmethod
    def from_document(cls, value):
        """Unknown schemas/fields are errors, never first-run defaults."""
        if (
            type(value) is not dict
            or set(value)
            != {
                "version",
                "revision",
                "appearances",
                "preferred_entry_id",
                "hidden_entry_ids",
                "note_startup_revision",
            }
            or type(value["version"]) is not int
            or value["version"] != SETTINGS_SCHEMA_VERSION
        ):
            raise BoardSettingsError("invalid_board_settings")
        preferred = value["preferred_entry_id"]
        if preferred is not None:
            identity(preferred)
        profiles = appearances(value["appearances"])
        hidden = hidden_entries(value["hidden_entry_ids"])
        note_revision = revision(value["note_startup_revision"])
        if (
            (note_revision != 0 and preferred != VIRTUAL_NOTE_STARTUP_ENTRY_ID)
            or VIRTUAL_NOTE_STARTUP_ENTRY_ID in dict(profiles)
            or not set(hidden).issubset(dict(profiles))
            or preferred in hidden
        ):
            raise BoardSettingsError("invalid_board_settings")
        return cls(revision(value["revision"]), profiles, preferred, hidden, note_revision)

    def document(self):
        return {
            "version": SETTINGS_SCHEMA_VERSION,
            "revision": str(self.revision),
            "appearances": [{"entry_id": key, "appearance": value} for key, value in self.profiles],
            "preferred_entry_id": self.preferred,
            "hidden_entry_ids": list(self.hidden),
            "note_startup_revision": str(self.note_startup_revision),
        }

    def edit(
        self,
        request,
        configured,
        *,
        hidden_entry_ids=None,
        virtual_note_admitted=False,
        note_startup_revision=None,
    ):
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
        hidden = self.hidden
        if hidden_entry_ids is not None:
            incoming_hidden = set(hidden_entries(hidden_entry_ids))
            if not incoming_hidden.issubset(known | set(self.hidden)):
                raise BoardSettingsError("board_settings_changed")
            hidden = tuple(sorted((set(self.hidden) - known) | incoming_hidden))
        preferred = request["preferred_entry_id"]
        if preferred is not None:
            identity(preferred)
            if preferred not in known and preferred != self.preferred:
                if preferred != VIRTUAL_NOTE_STARTUP_ENTRY_ID or not virtual_note_admitted:
                    raise BoardSettingsError("board_settings_changed")
            if preferred in hidden:
                if preferred not in self.hidden and preferred == self.preferred:
                    preferred = None
                else:
                    raise BoardSettingsError("invalid_board_settings")
        merged = dict(self.profiles) | incoming
        if len(merged) > MAX_PROFILES:
            raise BoardSettingsError("board_settings_limit")
        profiles = tuple(sorted(merged.items()))
        note_revision = 0
        if preferred == VIRTUAL_NOTE_STARTUP_ENTRY_ID:
            note_revision = (
                self.note_startup_revision
                if note_startup_revision is None
                else note_startup_revision
            )
            if type(note_revision) is not int or not 0 <= note_revision <= MAX_REVISION:
                raise BoardSettingsError("invalid_board_settings")
        preference_changed = (
            preferred != self.preferred or note_revision != self.note_startup_revision
        )
        if profiles == self.profiles and not preference_changed and hidden == self.hidden:
            return self
        if self.revision == MAX_REVISION:
            raise BoardSettingsError("board_settings_limit")
        return BoardSettings(self.revision + 1, profiles, preferred, hidden, note_revision)
