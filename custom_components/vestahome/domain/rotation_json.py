"""Strict product-scoped playback snapshots, separate from saved metadata and run claims."""

import json
from collections.abc import Iterable
from typing import Literal, Never, NotRequired, TypedDict, cast
from uuid import UUID

from .message import LogicalMessage, MessageData, NoteMessage
from .rotations import (
    BoardRotation,
    RotationEntry,
    RotationError,
    RotationTiming,
    RotationTransition,
)

MAX_CHARACTERS = 2 * 1024 * 1024


class TransitionData(TypedDict):
    strategy: str
    step_interval_ms: int | None
    step_size: int | None


class RotationEntryData(TypedDict):
    id: str
    board: str
    message: MessageData
    transition: TransitionData | None


class RotationData(TypedDict):
    version: int
    frequency_minutes: int
    duration_minutes: int
    entries: list[RotationEntryData]
    product: NotRequired[Literal["Note"]]


def fields(value: object, names: Iterable[str]) -> dict[object, object]:
    if type(value) is not dict:
        raise RotationError()
    document = cast(dict[object, object], value)
    if set(document) != set(names):
        raise RotationError()
    return document


def identity(value: object) -> UUID:
    if type(value) is not str:
        raise RotationError()
    result = UUID(value)
    if result.int == 0 or str(result) != value:
        raise RotationError()
    return result


def _pairs(values: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in values:
        if key in result:
            raise RotationError()
        result[key] = value
    return result


def _constant(_value: str) -> Never:
    raise RotationError()


def object_from_json(text: object, maximum: int = MAX_CHARACTERS) -> object:
    if type(text) is not str or not 1 <= len(text) <= maximum:
        raise RotationError()
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    except ValueError, TypeError, RecursionError:
        raise RotationError() from None


def from_json(text: object, *, product: str | None = "Flagship") -> BoardRotation:
    try:
        return _from_data(object_from_json(text), product)
    except ValueError, TypeError, KeyError, RecursionError, OverflowError:
        raise RotationError() from None


def from_data(value: object, *, product: str | None = "Flagship") -> BoardRotation:
    """Admit an already parsed definition with the same nested JSON size bound."""
    try:
        return RotationDocument(value).decode(product)
    except ValueError, TypeError, KeyError, RecursionError, OverflowError:
        raise RotationError() from None


class RotationDocument:
    """Keep the default-JSON size check and batch key on one parsed definition."""

    def __init__(self, value: object) -> None:
        self._value = value
        self.cache_key = json.dumps(value)
        if len(self.cache_key) > MAX_CHARACTERS:
            raise RotationError()

    def decode(self, product: str | None) -> BoardRotation:
        return _from_data(self._value, product)


def _infer_product(value: object) -> Literal["Flagship", "Note"]:
    marker = cast(dict[object, object], value).get("version") if type(value) is dict else None
    return "Note" if marker == 2 else "Flagship"


def _from_data(value: object, product: str | None) -> BoardRotation:
    if product is None:
        product = _infer_product(value)
    names = ("version", "frequency_minutes", "duration_minutes", "entries")
    if product == "Note":
        data = fields(value, (*names, "product"))
        if data["product"] != product:
            raise RotationError()
        version, message_type = 2, NoteMessage
    elif product == "Flagship":
        data = fields(value, names)
        version, message_type = 1, LogicalMessage
    else:
        raise RotationError()
    frequency, duration, entries = (
        data["frequency_minutes"],
        data["duration_minutes"],
        data["entries"],
    )
    if (
        type(data["version"]) is not int
        or data["version"] != version
        or type(entries) is not list
        or type(frequency) is not int
        or type(duration) is not int
    ):
        raise RotationError()
    timing = RotationTiming(frequency, duration)
    return BoardRotation(
        tuple(_entry(part, message_type) for part in cast(list[object], entries)), timing, product
    )


def _entry(value: object, message_type: type[LogicalMessage] | type[NoteMessage]) -> RotationEntry:
    data = fields(value, ("id", "board", "message", "transition"))
    transition = None
    if data["transition"] is not None:
        options = fields(data["transition"], ("strategy", "step_interval_ms", "step_size"))
        # The constructor checks the concrete values and bounds after the field check.
        transition = RotationTransition(**cast(TransitionData, options))
    return RotationEntry(
        identity(data["id"]),
        identity(data["board"]),
        message_type.from_data(data["message"]),
        transition,
    )


def to_data(value: BoardRotation) -> RotationData:
    if type(value) is not BoardRotation:
        raise RotationError()
    result: RotationData = {
        "version": 2 if value.product == "Note" else 1,
        "frequency_minutes": value.timing.frequency_minutes,
        "duration_minutes": value.timing.duration_minutes,
        "entries": [
            {
                "id": str(entry.id),
                "board": str(entry.board_id),
                "message": entry.message.to_data(),
                "transition": None
                if entry.transition is None
                else {
                    "strategy": entry.transition.strategy,
                    "step_interval_ms": entry.transition.step_interval_ms,
                    "step_size": entry.transition.step_size,
                },
            }
            for entry in value.entries
        ],
    }
    if value.product == "Note":
        result["product"] = "Note"
    return result


def to_json(value: BoardRotation) -> str:
    text = json.dumps(to_data(value), ensure_ascii=True, separators=(",", ":"))
    if len(text) > MAX_CHARACTERS:
        raise RotationError()
    return text
