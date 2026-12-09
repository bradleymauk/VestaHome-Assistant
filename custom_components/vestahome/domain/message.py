"""Immutable logical messages; native API codes are not part of this API."""

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Never, Self, TypedDict, TypeGuard, cast

from .values import COLUMNS, LOGICAL_VALUES, ROWS, VERSION

MAX_JSON_CHARACTERS = 128 * 1024
NOTE_ROWS = 3
NOTE_COLUMNS = 15
NOTE_VALUES = LOGICAL_VALUES.difference(("Degree",))

type Frame = tuple[tuple[str, ...], ...]


class MessageData(TypedDict):
    version: int
    rows: int
    columns: int
    bits: list[list[str]]


class MessageFormatError(ValueError):
    """A rejected logical message, with a stable code and payload-free summary."""

    code = "invalid_message"
    category = "validation"

    def __init__(self) -> None:
        super().__init__("Expected a complete version-one 6 by 22 logical message.")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise MessageFormatError()
        result[key] = value
    return result


def _reject_constant(_value: str) -> Never:
    raise MessageFormatError()


def _parse_document(text: object, error: type[MessageFormatError]) -> object:
    if type(text) is not str or not text or len(text) > MAX_JSON_CHARACTERS:
        raise error()
    try:
        return json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except ValueError, RecursionError:
        raise error() from None


def _document_bits(
    document: object, rows: int, columns: int, error: type[MessageFormatError]
) -> Frame:
    if type(document) is not dict:
        raise error()
    fields = cast(dict[object, object], document)
    if set(fields) != {"version", "rows", "columns", "bits"}:
        raise error()
    for field, expected in (("version", VERSION), ("rows", rows), ("columns", columns)):
        if type(fields[field]) is not int or fields[field] != expected:
            raise error()
    # The frame constructor validates and freezes these untrusted rows.
    return cast(Frame, fields["bits"])


def _is_frame_sequence(value: object) -> TypeGuard[Sequence[object]]:
    return isinstance(value, (tuple, list))


def _freeze_bits(
    bits: object, rows: int, columns: int, values: Collection[str], error: type[MessageFormatError]
) -> Frame:
    if not _is_frame_sequence(bits) or len(bits) != rows:
        raise error()
    frozen: list[tuple[str, ...]] = []
    for row in bits:
        if not _is_frame_sequence(row) or len(row) != columns:
            raise error()
        logical_row: list[str] = []
        for value in row:
            if type(value) is not str or value not in values:
                raise error()
            logical_row.append(value)
        frozen.append(tuple(logical_row))
    return tuple(frozen)


@dataclass(frozen=True, slots=True, repr=False)
class LogicalMessage:
    """A complete, immutable board using exact ordinal logical value names."""

    bits: Frame

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "bits", _freeze_bits(self.bits, ROWS, COLUMNS, LOGICAL_VALUES, MessageFormatError)
        )

    @classmethod
    def blank(cls) -> Self:
        """Create a new all-Blank board without shared mutable rows."""
        return cls(tuple(("Blank",) * COLUMNS for _ in range(ROWS)))

    @classmethod
    def from_json(cls, text: object) -> Self:
        """Parse strict portable JSON without exposing rejected input in errors."""
        return cls.from_data(_parse_document(text, MessageFormatError))

    @classmethod
    def from_data(cls, document: object) -> Self:
        """Validate a parsed logical object; JSON callers still reject duplicate keys."""
        return cls(_document_bits(document, ROWS, COLUMNS, MessageFormatError))

    def to_data(self) -> MessageData:
        """Return detached portable rows without a JSON encode/decode round trip."""
        return {
            "version": VERSION,
            "rows": ROWS,
            "columns": COLUMNS,
            "bits": [list(row) for row in self.bits],
        }

    def to_json(self) -> str:
        """Serialize every position using logical names, never native codes."""
        return json.dumps(
            {"version": VERSION, "rows": ROWS, "columns": COLUMNS, "bits": self.bits},
            separators=(",", ":"),
            allow_nan=False,
        )


class NoteMessageFormatError(MessageFormatError):
    """Reject incomplete Note frames and values unsupported on Note."""

    def __init__(self) -> None:
        ValueError.__init__(self, "Expected a complete 3 by 15 logical Note message.")


@dataclass(frozen=True, slots=True, repr=False)
class NoteMessage:
    """One immutable Note frame in logical bit names, with Heart in place of Degree."""

    bits: Frame

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "bits",
            _freeze_bits(self.bits, NOTE_ROWS, NOTE_COLUMNS, NOTE_VALUES, NoteMessageFormatError),
        )

    @classmethod
    def blank(cls) -> Self:
        """Create an all-Blank Note."""
        return cls(tuple(("Blank",) * NOTE_COLUMNS for _ in range(NOTE_ROWS)))

    @classmethod
    def from_json(cls, text: object) -> Self:
        """Parse a portable Note frame, rejecting ambiguous and oversized documents."""
        return cls.from_data(_parse_document(text, NoteMessageFormatError))

    @classmethod
    def from_data(cls, document: object) -> Self:
        """Validate a portable Note frame without accepting Flagship dimensions."""
        return cls(_document_bits(document, NOTE_ROWS, NOTE_COLUMNS, NoteMessageFormatError))

    def to_data(self) -> MessageData:
        """Return detached portable rows of logical bit names."""
        return {
            "version": VERSION,
            "rows": NOTE_ROWS,
            "columns": NOTE_COLUMNS,
            "bits": [list(row) for row in self.bits],
        }

    def to_json(self) -> str:
        """Serialize a complete Note frame with logical bit names."""
        return json.dumps(self.to_data(), separators=(",", ":"), allow_nan=False)


def _board_frame_type(product: object) -> type[LogicalMessage] | type[NoteMessage]:
    if product == "Flagship":
        return LogicalMessage
    if product == "Note":
        return NoteMessage
    raise ValueError("Unsupported board product.")


def decode_board_frame(product: object, text: object) -> LogicalMessage | NoteMessage:
    """Decode a stored frame using its explicit product, independently of shape."""
    return _board_frame_type(product).from_json(text)


def validate_board_frame(product: object, document: object) -> LogicalMessage | NoteMessage:
    """Validate a frame already parsed by its enclosing store."""
    return _board_frame_type(product).from_data(document)
