"""Immutable run evidence and stable occurrence cursor; no HA, SQL or timer."""

from collections.abc import Container
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from .library import LibraryError
from .rotations import MINIMUM_OCCURRENCES, TICKS_PER_MINUTE, BoardRotation


class RunError(LibraryError):
    def __init__(self, code: str = "invalid_rotation_run") -> None:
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


class FirstSlotOutcome(StrEnum):
    """The retained initial delivery, independent of later playback or run status."""

    PUBLISHED = "published"
    SKIPPED = "rotation_source"
    BLOCKED = "blocked"
    UNCERTAIN = "delivery_uncertain"
    EMPTY = "rotation_empty"
    MINIMUM = "rotation_minimum"

    def schedule_reason(self, *, manual: bool) -> str:
        if self is FirstSlotOutcome.BLOCKED and not manual:
            return "rotation_conflict"
        return self.value


def _is_identity(value: object, *, allow_zero: bool = False) -> bool:
    return isinstance(value, UUID) and (allow_zero or value.int != 0)


@dataclass(frozen=True, slots=True, repr=False)
class RunSlot:
    slot: int
    entry: UUID
    entry_index: int
    outcome: SlotOutcome
    at_utc: datetime

    def __post_init__(self) -> None:
        if (
            type(self.slot) is not int
            or not 0 <= self.slot < 120
            or type(self.entry_index) is not int
            or self.entry_index < 0
            or not _is_identity(self.entry)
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
    source: str = "physical"

    def __post_init__(self) -> None:
        if (
            not _is_identity(self.id)
            or self.source not in ("physical", "playground")
            or not _is_identity(self.target, allow_zero=True)
            or not _is_identity(self.group)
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
        last = self.last
        if (
            last is not None
            and last.outcome == SlotOutcome.CLAIMED
            and self.status not in {RunStatus.ACTIVE, RunStatus.UNCERTAIN}
            or self.status == RunStatus.UNCERTAIN
            and (last is None or last.outcome not in {SlotOutcome.CLAIMED, SlotOutcome.UNCERTAIN})
            or self.status == RunStatus.ACKNOWLEDGED
            and (last is None or last.outcome != SlotOutcome.UNCERTAIN)
        ):
            raise RunError()

    @property
    def last(self) -> RunSlot | None:
        return self.slots[-1] if self.slots else None

    @property
    def first_outcome(self) -> FirstSlotOutcome:
        if self.slots and self.slots[0].slot == 0:
            match self.slots[0].outcome:
                case SlotOutcome.PUBLISHED:
                    return FirstSlotOutcome.PUBLISHED
                case SlotOutcome.SKIPPED:
                    return FirstSlotOutcome.SKIPPED
                case SlotOutcome.BLOCKED:
                    return FirstSlotOutcome.BLOCKED
                case SlotOutcome.UNCERTAIN | SlotOutcome.CLAIMED:
                    return FirstSlotOutcome.UNCERTAIN
        if self.status == RunStatus.EMPTY:
            return FirstSlotOutcome.EMPTY
        if self.status == RunStatus.INTERRUPTED:
            return FirstSlotOutcome.MINIMUM
        if self.status == RunStatus.BLOCKED:
            return FirstSlotOutcome.BLOCKED
        return FirstSlotOutcome.UNCERTAIN


def valid_name(value: object) -> bool:
    try:
        return (
            type(value) is str
            and bool(value.strip())
            and len(value.encode("utf-16-le")) <= 160
            and not any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in value)
        )
    except UnicodeError:
        return False


def membership_status(definition: BoardRotation, available: Container[UUID]) -> RunStatus:
    """Count occurrences, including repeats; never shorten the immutable run sequence."""
    count = sum(entry.board_id in available for entry in definition.entries)
    return (
        RunStatus.ACTIVE
        if count >= MINIMUM_OCCURRENCES
        else RunStatus.EMPTY
        if not count
        else RunStatus.INTERRUPTED
    )


def next_slot(
    run: RunRecord, elapsed_ticks: int, available: Container[UUID]
) -> tuple[int, int] | None:
    if type(elapsed_ticks) is not int or elapsed_ticks < 0:
        raise RunError()
    last = run.last
    if run.status != RunStatus.ACTIVE or last is not None and last.outcome == SlotOutcome.CLAIMED:
        return None
    if elapsed_ticks >= run.definition.timing.duration_minutes * TICKS_PER_MINUTE:
        return None
    slot = elapsed_ticks // (run.definition.timing.frequency_minutes * TICKS_PER_MINUTE)
    if (
        elapsed_ticks - slot * run.definition.timing.frequency_minutes * TICKS_PER_MINUTE
        > TICKS_PER_MINUTE
    ):
        return None
    if last is not None and slot <= last.slot:
        return None
    count = len(run.definition.entries)
    start = ((last.entry_index if last else -1) + slot - (last.slot if last else -1)) % count
    for offset in range(count):
        index = (start + offset) % count
        if run.definition.entries[index].board_id in available:
            return slot, index
    return None
    return None
