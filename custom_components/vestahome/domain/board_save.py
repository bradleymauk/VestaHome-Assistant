"""Secret-free combined-save intent, independent of HA and filesystem owners."""

import re
from dataclasses import dataclass
from uuid import UUID

from ..const import DEFAULT_POLL_INTERVAL_MINUTES, POLL_INTERVAL_OPTION, valid_poll_interval
from .board_settings import (
    MAX_BOARDS,
    VIRTUAL_NOTE_STARTUP_ENTRY_ID,
    BoardSettings,
    BoardSettingsError,
    identity,
)
from .configuration import normalize_setup_origin
from .hardware_identity import board_identity


@dataclass(frozen=True, repr=False)
class NativeBoardSettings:
    """Public native metadata and address; never credentials or arbitrary entry data."""

    entry_id: str
    name: str
    virtual: bool
    device_id: str | None
    area_id: str | None
    polling: bool
    special_bit: str = "Heart"
    board_id: str = ""
    origin: str = ""
    subscribe_to_updates: bool = True
    poll_interval_minutes: int = DEFAULT_POLL_INTERVAL_MINUTES
    product: str = "Flagship"

    @classmethod
    def from_document(cls, value):
        if type(value) is not dict or set(value) - {
            "special_bit",
            "board_id",
            "origin",
            "subscribe_to_updates",
            POLL_INTERVAL_OPTION,
            "product",
        } != {
            "entry_id",
            "name",
            "virtual",
            "device_id",
            "area_id",
            "polling",
        }:
            raise BoardSettingsError("invalid_board_settings")
        try:
            if (
                type(value.get("board_id", "")) is not str
                or type(value.get("origin", "")) is not str
            ):
                raise ValueError()
            if value.get("board_id"):
                if board_identity(value["board_id"]) != value["board_id"]:
                    raise ValueError()
            if value.get("origin"):
                value = value | {"origin": normalize_setup_origin(value["origin"])}
            if type(value.get("subscribe_to_updates", True)) is not bool:
                raise ValueError()
        except ValueError:
            raise BoardSettingsError("invalid_board_settings") from None
        identity(value["entry_id"])
        if (
            type(value["name"]) is not str
            or not value["name"].strip()
            or len(value["name"]) > 256
            or any(ord(character) < 32 for character in value["name"])
            or type(value["virtual"]) is not bool
            or type(value["polling"]) is not bool
            or not valid_poll_interval(
                value.get(POLL_INTERVAL_OPTION, DEFAULT_POLL_INTERVAL_MINUTES)
            )
            or (value["virtual"] and POLL_INTERVAL_OPTION in value)
            or value.get("special_bit", "Heart") not in ("Heart", "Degree")
            or value.get("product", "Flagship") not in ("Flagship", "Note")
            or (
                value.get("product") == "Note"
                and (value["virtual"] or value.get("special_bit", "Heart") != "Heart")
            )
            or (value["device_id"] is None and value["area_id"] is not None)
        ):
            raise BoardSettingsError("invalid_board_settings")
        for field in ("device_id", "area_id"):
            if value[field] is not None:
                identity(value[field])
        return cls(**value)

    def document(self):
        return {
            "entry_id": self.entry_id,
            "name": self.name,
            "virtual": self.virtual,
            "device_id": self.device_id,
            "area_id": self.area_id,
            "polling": self.polling,
            **({"special_bit": self.special_bit} if self.special_bit != "Heart" else {}),
            **({"product": self.product} if self.product != "Flagship" else {}),
            **({"board_id": self.board_id} if self.board_id else {}),
            **({"origin": self.origin} if self.origin else {}),
            **({"subscribe_to_updates": False} if not self.subscribe_to_updates else {}),
            **(
                {POLL_INTERVAL_OPTION: self.poll_interval_minutes}
                if not self.virtual and self.poll_interval_minutes != DEFAULT_POLL_INTERVAL_MINUTES
                else {}
            ),
        }

    def accepts_intermediate(self, current, proposed):
        """Recovery may see either endpoint per field, but not an unrelated edit."""
        return (
            current.entry_id == self.entry_id == proposed.entry_id
            and current.virtual == self.virtual == proposed.virtual
            and current.product == self.product == proposed.product
            and current.device_id == self.device_id == proposed.device_id
            and current.board_id == self.board_id == proposed.board_id
            and current.origin in (self.origin, proposed.origin)
            and current.subscribe_to_updates
            in (self.subscribe_to_updates, proposed.subscribe_to_updates)
            and current.name in (self.name, proposed.name)
            and current.area_id in (self.area_id, proposed.area_id)
            and current.polling in (self.polling, proposed.polling)
            and current.poll_interval_minutes
            in (self.poll_interval_minutes, proposed.poll_interval_minutes)
            and current.special_bit in (self.special_bit, proposed.special_bit)
        )


def native_boards(value):
    if type(value) is not list or len(value) > MAX_BOARDS:
        raise BoardSettingsError("invalid_board_settings")
    result = tuple(NativeBoardSettings.from_document(row) for row in value)
    keys = [row.entry_id for row in result]
    if len(keys) != len(set(keys)):
        raise BoardSettingsError("invalid_board_settings")
    return tuple(sorted(result, key=lambda row: row.entry_id))


@dataclass(frozen=True, repr=False)
class BoardSaveIntent:
    """Complete public before/after settings; no commands, keys or board content."""

    before: BoardSettings
    after: BoardSettings
    native_before: tuple[NativeBoardSettings, ...]
    native_after: tuple[NativeBoardSettings, ...]
    completed: bool = False
    actor_id: str | None = None
    operation_id: str | None = None

    def retains_native_values(self, rows):
        """Completed receipts fence changed values, not later registry membership.

        Config-entry deletion/addition is independently owned by HA. Surviving
        entries must still match, preserving recovery of lost debounced writes.
        """
        expected = {row.entry_id: row for row in self.native_after}
        return all(row == expected.get(row.entry_id, row) for row in rows)

    @classmethod
    def from_document(cls, value):
        if type(value) is not dict or set(value) != {
            "before",
            "after",
            "native_before",
            "native_after",
            "completed",
            "actor_id",
            "operation_id",
        }:
            raise BoardSettingsError("invalid_board_settings")
        actor, operation = value["actor_id"], value["operation_id"]
        if (actor is None) != (operation is None):
            raise BoardSettingsError("invalid_board_settings")
        if actor is not None:
            if type(actor) is not str or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", actor) is None:
                raise BoardSettingsError("invalid_board_settings")
            try:
                if (
                    type(operation) is not str
                    or str(UUID(operation)) != operation
                    or not UUID(operation).int
                ):
                    raise ValueError
            except ValueError:
                raise BoardSettingsError("invalid_board_settings") from None
        if type(value["completed"]) is not bool:
            raise BoardSettingsError("invalid_board_settings")
        before = BoardSettings.from_document(value["before"])
        after = BoardSettings.from_document(value["after"])
        old, new = native_boards(value["native_before"]), native_boards(value["native_after"])
        if len(old) != len(new) or any(
            not previous.accepts_intermediate(previous, proposed)
            or (previous.virtual and previous.polling != proposed.polling)
            for previous, proposed in zip(old, new, strict=True)
        ):
            raise BoardSettingsError("invalid_board_settings")
        keys = {row.entry_id for row in old}
        preference_only = (
            old == new and before.profiles == after.profiles and before.hidden == after.hidden
        )
        if (
            preference_only
            and before.preferred == VIRTUAL_NOTE_STARTUP_ENTRY_ID
            and after.preferred is None
        ):
            expected = before.clear_hidden_note_startup()
        elif (
            preference_only
            and after.preferred is not None
            and (before.preferred, before.note_startup_revision)
            != (after.preferred, after.note_startup_revision)
        ):
            expected = before.select_startup(
                str(before.revision),
                after.preferred,
                available=keys,
                note_revision=after.note_startup_revision,
            )
        else:
            expected = cls._full_edit(before, after, keys)
        if expected != after:
            raise BoardSettingsError("invalid_board_settings")
        return cls(before, after, old, new, value["completed"], actor, operation)

    @staticmethod
    def _full_edit(before, after, keys):
        return before.edit(
            {
                "revision": str(before.revision),
                "appearances": [
                    {"entry_id": key, "appearance": finish}
                    for key, finish in after.profiles
                    if key in keys
                ],
                "preferred_entry_id": after.preferred,
            },
            keys,
            hidden_entry_ids=list(after.hidden),
            virtual_note_admitted=after.preferred == VIRTUAL_NOTE_STARTUP_ENTRY_ID,
            note_startup_revision=after.note_startup_revision,
        )

    def document(self):
        return {
            "before": self.before.document(),
            "after": self.after.document(),
            "native_before": [row.document() for row in self.native_before],
            "native_after": [row.document() for row in self.native_after],
            "completed": self.completed,
            "actor_id": self.actor_id,
            "operation_id": self.operation_id,
        }

    def accepts(self, state, current):
        rows = tuple(sorted(current, key=lambda row: row.entry_id))
        return (
            state in (self.before, self.after)
            and len(rows) == len(self.native_before)
            and all(
                old.accepts_intermediate(now, new)
                for old, now, new in zip(self.native_before, rows, self.native_after, strict=True)
            )
        )
