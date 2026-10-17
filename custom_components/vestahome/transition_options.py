"""Shared provider-independent admission for existing transition command options."""

from .const import MAX_TRANSITION_INTEGER
from .errors import InvalidTransition

STRATEGIES = ("column", "reverse-column", "edges-to-center", "row", "diagonal", "random")


def validate_transition(*, strategy=None, step_interval_ms=None, step_size=None):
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
