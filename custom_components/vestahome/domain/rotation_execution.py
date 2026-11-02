"""Immutable run evidence and stable occurrence cursor; no HA, SQL or timer."""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from .library import LibraryError
from .rotations import MINIMUM_OCCURRENCES, TICKS_PER_MINUTE, BoardRotation


class RunError(LibraryError):
    def __init__(self, code="invalid_rotation_run"):
        super().__init__(code)


class RunStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    REPLACED = "replaced"
    INTERRUPTED = "interrupted"
    UNCERTAIN = "uncertain"
    EMPTY = "empty"
    BLOCKED = "blocked"
    ACKNOWLEDGED = "acknowledged"


class SlotOutcome(StrEnum):
    CLAIMED = "claimed"
    PUBLISHED = "published"
    UNCERTAIN = "uncertain"
    BLOCKED = "blocked"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True, repr=False)
class RunSlot:
    slot: int
    entry: UUID
    entry_index: int
    outcome: SlotOutcome
    at_utc: datetime

    def __post_init__(self):
        if (
            type(self.slot) is not int
            or not 0 <= self.slot < 120
            or type(self.entry_index) is not int
            or self.entry_index < 0
            or not isinstance(self.entry, UUID)
            or not self.entry.int
            or type(self.outcome) is not SlotOutcome
            or type(self.at_utc) is not datetime
            or self.at_utc.utcoffset() != UTC.utcoffset(self.at_utc)
        ):
            raise RunError()


@dataclass(frozen=True, slots=True, repr=False)
class RunRecord:
    id: UUID
    target: UUID
    publisher: str | None
    group: UUID
    name: str
    definition: BoardRotation
    started_utc: datetime
    revision: int = 0
    status: RunStatus = RunStatus.ACTIVE
    slots: tuple[RunSlot, ...] = ()

    def __post_init__(self):
        if (
            not isinstance(self.id, UUID)
            or not self.id.int
            or not isinstance(self.target, UUID)
            or not isinstance(self.group, UUID)
            or not self.group.int
            or type(self.revision) is not int
            or not 0 <= self.revision < 2**63
            or not valid_name(self.name)
            or type(self.definition) is not BoardRotation
            or len(self.definition.entries) > 120
            or not self.definition.has_content
            or type(self.status) is not RunStatus
            or type(self.started_utc) is not datetime
            or self.started_utc.utcoffset() != UTC.utcoffset(self.started_utc)
            or type(self.slots) is not tuple
            or len(self.slots) > 120
        ):
            raise RunError()
        if self.publisher is not None and (
            type(self.publisher) is not str
            or not 1 <= len(self.publisher) <= 256
            or any(not 33 <= ord(char) <= 126 for char in self.publisher)
        ):
            raise RunError()
        previous = -1
        previous_time = self.started_utc
        for index, slot in enumerate(self.slots):
            if (
                type(slot) is not RunSlot
                or slot.slot <= previous
                or slot.entry_index >= len(self.definition.entries)
                or self.definition.entries[slot.entry_index].id != slot.entry
                or slot.slot * self.definition.timing.frequency_minutes
                >= self.definition.timing.duration_minutes
                or slot.at_utc < previous_time
                or (slot.at_utc - self.started_utc).total_seconds()
                < slot.slot * self.definition.timing.frequency_minutes * 60
                or (slot.at_utc - self.started_utc).total_seconds()
                > slot.slot * self.definition.timing.frequency_minutes * 60 + 60
                or index < len(self.slots) - 1
                and slot.outcome == SlotOutcome.CLAIMED
            ):
                raise RunError()
            previous = slot.slot
            previous_time = slot.at_utc
        if (
            self.last
            and self.last.outcome == SlotOutcome.CLAIMED
            and self.status not in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}
            or self.status == RunStatus.UNCERTAIN
            and (
                self.last is None
                or self.last.outcome not in {SlotOutcome.CLAIMED, SlotOutcome.UNCERTAIN}
            )
            or self.status == RunStatus.ACKNOWLEDGED
            and (self.last is None or self.last.outcome != SlotOutcome.UNCERTAIN)
        ):
            raise RunError()

    @property
    def last(self):
        return self.slots[-1] if self.slots else None


def valid_name(value):
    try:
        return (
            type(value) is str
            and bool(value.strip())
            and len(value.encode("utf-16-le")) <= 160
            and not any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in value)
        )
    except UnicodeError:
        return False


def membership_status(definition, available):
    """Count occurrences, including repeats; never shorten the immutable run sequence."""
    count = sum(entry.board_id in available for entry in definition.entries)
    return (
        RunStatus.ACTIVE
        if count >= MINIMUM_OCCURRENCES
        else RunStatus.EMPTY
        if not count
        else RunStatus.INTERRUPTED
    )


def next_slot(run, elapsed_ticks, available):
    if type(elapsed_ticks) is not int or elapsed_ticks < 0:
        raise RunError()
    if run.status != RunStatus.ACTIVE or run.last and run.last.outcome == SlotOutcome.CLAIMED:
        return None
    if elapsed_ticks >= run.definition.timing.duration_minutes * TICKS_PER_MINUTE:
        return None
    slot = elapsed_ticks // (run.definition.timing.frequency_minutes * TICKS_PER_MINUTE)
    if (
        elapsed_ticks - slot * run.definition.timing.frequency_minutes * TICKS_PER_MINUTE
        > TICKS_PER_MINUTE
    ):
        return None
    if run.last and slot <= run.last.slot:
        return None
    count = len(run.definition.entries)
    start = (
        (run.last.entry_index if run.last else -1) + slot - (run.last.slot if run.last else -1)
    ) % count
    for offset in range(count):
        index = (start + offset) % count
        if run.definition.entries[index].board_id in available:
            return slot, index
    return None
