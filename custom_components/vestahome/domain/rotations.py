"""Immutable rotation definitions and elapsed slots; no timer, transport or authority."""

from dataclasses import dataclass
from uuid import UUID

from ..errors import InvalidTransition
from ..transition_options import validate_transition
from .connected_access import COLOR_FIELD, group_identity
from .connected_ownership import Ownership
from .message import LogicalMessage
from .rotation_sources import BLANK_SOURCE_MESSAGE, is_blank_source

TICKS_PER_MINUTE = 600_000_000
MINIMUM_OCCURRENCES = 2
_COLOR_FIELD_ID = UUID(COLOR_FIELD)


def is_eligible_source(identity):
    """Stable source eligibility only; names, captured pixels and authority are independent."""
    return isinstance(identity, UUID) and bool(identity.int) and identity != _COLOR_FIELD_ID


def can_include_source(current_group, source):
    """Additional source restriction: own-group private or public, regardless of role."""
    if not isinstance(source, Ownership):
        raise RotationError()
    if current_group is not None and not group_identity(current_group):
        return False
    return not source.private or (current_group is not None and source.owner_group == current_group)


class RotationError(ValueError):
    """Payload-free rotation admission failure."""

    def __init__(self):
        super().__init__("invalid_rotation")


@dataclass(frozen=True, slots=True)
class RotationTiming:
    """Minute choices shared with the desktop editor; defaults are five and twenty."""

    frequency_minutes: int = 5
    duration_minutes: int = 20

    def __post_init__(self):
        frequency, duration = self.frequency_minutes, self.duration_minutes
        if (
            type(frequency) is not int
            or not 2 <= frequency <= 60
            or (frequency != 2 and frequency % 5 != 0)
            or type(duration) is not int
            or not 10 <= duration <= 240
            or duration % 5 != 0
        ):
            raise RotationError()


@dataclass(frozen=True, slots=True)
class RotationTransition:
    """An occurrence's provider-independent, immutable transition options."""

    strategy: str
    step_interval_ms: int | None = None
    step_size: int | None = None

    def __post_init__(self):
        if self.strategy is None:
            raise RotationError()
        try:
            validate_transition(
                strategy=self.strategy,
                step_interval_ms=self.step_interval_ms,
                step_size=self.step_size,
            )
        except InvalidTransition:
            raise RotationError() from None


def _identity(value):
    if not isinstance(value, UUID) or value.int == 0:
        raise RotationError()


@dataclass(frozen=True, slots=True, repr=False)
class RotationEntry:
    """One occurrence: distinct identities allow repeated boards with different transitions."""

    id: UUID
    board_id: UUID
    message: LogicalMessage
    transition: RotationTransition | None = None

    def __post_init__(self):
        _identity(self.id)
        _identity(self.board_id)
        if not isinstance(self.message, LogicalMessage) or (
            self.transition is not None and not isinstance(self.transition, RotationTransition)
        ):
            raise RotationError()
        if is_blank_source(self.board_id) and self.message != BLANK_SOURCE_MESSAGE:
            raise RotationError()


@dataclass(frozen=True, slots=True)
class RotationPosition:
    """Intended slot and next elapsed boundary; never proof of a successful send."""

    slot: int
    entry_index: int
    next_boundary_ticks: int


@dataclass(frozen=True, slots=True, repr=False)
class BoardRotation:
    """Defensively owned order and timing; empty drafts grant no execution authority."""

    entries: tuple[RotationEntry, ...]
    timing: RotationTiming = RotationTiming()

    def __post_init__(self):
        if not isinstance(self.entries, (tuple, list)) or not isinstance(
            self.timing, RotationTiming
        ):
            raise RotationError()
        captured = tuple(self.entries)
        if any(not isinstance(entry, RotationEntry) for entry in captured) or len(
            {entry.id for entry in captured}
        ) != len(captured):
            raise RotationError()
        object.__setattr__(self, "entries", captured)

    @property
    def has_content(self):
        return bool(self.entries)

    @property
    def has_required_occurrences(self):
        """New operations need two occurrences; retained/pruned definitions stay readable."""
        return len(self.entries) >= MINIMUM_OCCURRENCES

    @property
    def sources_eligible(self):
        """Retained definitions can remain readable even when new references are forbidden."""
        return all(is_eligible_source(entry.board_id) for entry in self.entries)

    @property
    def can_admit(self):
        """Minimum and source eligibility, without granting permissions or provider access."""
        return self.has_required_occurrences and self.sources_eligible

    def without_board(self, board_id):
        """Remove all references by stable source identity, keeping remaining order and timing."""
        _identity(board_id)
        return BoardRotation(
            tuple(entry for entry in self.entries if entry.board_id != board_id), self.timing
        )

    def position_at(self, elapsed_ticks):
        """Calculate the current slot directly, without producing catch-up sends."""
        if type(elapsed_ticks) is not int or not 0 <= elapsed_ticks <= 2**63 - 1:
            raise RotationError()
        duration = self.timing.duration_minutes * TICKS_PER_MINUTE
        if not self.entries or elapsed_ticks >= duration:
            return None
        frequency = self.timing.frequency_minutes * TICKS_PER_MINUTE
        slot = elapsed_ticks // frequency
        return RotationPosition(
            slot, slot % len(self.entries), min((slot + 1) * frequency, duration)
        )
