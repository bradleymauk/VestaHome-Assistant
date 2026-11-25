"""Strict version-one playback snapshots, separate from saved metadata and run claims."""

import json
from uuid import UUID

from .message import LogicalMessage
from .rotations import (
    BoardRotation,
    RotationEntry,
    RotationError,
    RotationTiming,
    RotationTransition,
)

MAX_CHARACTERS = 2 * 1024 * 1024


def fields(value, names):
    if type(value) is not dict or set(value) != set(names):
        raise RotationError()


def identity(value):
    if type(value) is not str:
        raise RotationError()
    result = UUID(value)
    if result.int == 0 or str(result) != value:
        raise RotationError()
    return result


def _pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise RotationError()
        result[key] = value
    return result


def _constant(_value):
    raise RotationError()


def object_from_json(text, maximum=MAX_CHARACTERS):
    if type(text) is not str or not 1 <= len(text) <= maximum:
        raise RotationError()
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    except ValueError, TypeError, RecursionError:
        raise RotationError() from None


def from_json(text):
    try:
        return _from_data(object_from_json(text))
    except ValueError, TypeError, KeyError, RecursionError, OverflowError:
        raise RotationError() from None


def from_data(value):
    """Admit an already parsed definition with the same nested JSON size bound."""
    try:
        # Saved metadata previously encoded this nested definition with json.dumps
        # defaults before parsing again. Retain that exact length boundary.
        if len(json.dumps(value)) > MAX_CHARACTERS:
            raise RotationError()
        return _from_data(value)
    except ValueError, TypeError, KeyError, RecursionError, OverflowError:
        raise RotationError() from None


def _from_data(value):
    try:
        fields(value, ("version", "frequency_minutes", "duration_minutes", "entries"))
        if (
            type(value["version"]) is not int
            or value["version"] != 1
            or type(value["entries"]) is not list
        ):
            raise RotationError()
        timing = RotationTiming(value["frequency_minutes"], value["duration_minutes"])
        return BoardRotation(tuple(_entry(part) for part in value["entries"]), timing)
    except ValueError, TypeError, KeyError, RecursionError, OverflowError:
        raise RotationError() from None


def _entry(value):
    fields(value, ("id", "board", "message", "transition"))
    transition = value["transition"]
    if transition is not None:
        fields(transition, ("strategy", "step_interval_ms", "step_size"))
        transition = RotationTransition(**transition)
    return RotationEntry(
        identity(value["id"]),
        identity(value["board"]),
        LogicalMessage.from_data(value["message"]),
        transition,
    )


def to_data(value):
    if type(value) is not BoardRotation:
        raise RotationError()
    return dict(
        version=1,
        frequency_minutes=value.timing.frequency_minutes,
        duration_minutes=value.timing.duration_minutes,
        entries=[
            dict(
                id=str(entry.id),
                board=str(entry.board_id),
                message=entry.message.to_data(),
                transition=None
                if entry.transition is None
                else dict(
                    strategy=entry.transition.strategy,
                    step_interval_ms=entry.transition.step_interval_ms,
                    step_size=entry.transition.step_size,
                ),
            )
            for entry in value.entries
        ],
    )


def to_json(value):
    text = json.dumps(to_data(value), ensure_ascii=True, separators=(",", ":"))
    if len(text) > MAX_CHARACTERS:
        raise RotationError()
    return text
