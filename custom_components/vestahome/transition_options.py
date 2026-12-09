"""Shared provider-independent admission for existing transition command options."""

from ._transition_catalog import STRATEGIES
from .const import MAX_TRANSITION_INTEGER
from .domain.message import NOTE_COLUMNS
from .errors import InvalidTransition


def validate_transition(
    *, strategy: object = None, step_interval_ms: object = None, step_size: object = None
) -> None:
    if strategy is None:
        if step_interval_ms is not None or step_size is not None:
            raise InvalidTransition()
    elif type(strategy) is not str or strategy not in STRATEGIES:
        raise InvalidTransition()
    for value, minimum in ((step_interval_ms, 0), (step_size, 1)):
        if value is not None and (
            type(value) is not int or not minimum <= value <= MAX_TRANSITION_INTEGER
        ):
            raise InvalidTransition()


def validate_note_transition(
    *, strategy: object = None, step_interval_ms: object = None, step_size: object = None
) -> None:
    """Admit strategies for a single Note and bound the column group to its width."""
    validate_transition(strategy=strategy, step_interval_ms=step_interval_ms, step_size=step_size)
    if strategy not in (None, "column", "reverse-column") or (
        type(step_size) is int and step_size > NOTE_COLUMNS
    ):
        raise InvalidTransition()
