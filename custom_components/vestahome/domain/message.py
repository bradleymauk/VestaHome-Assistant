"""Immutable logical messages; native API codes are not part of this API."""

import json
from dataclasses import dataclass

from .values import COLUMNS, LOGICAL_VALUES, ROWS, VERSION

MAX_JSON_CHARACTERS = 128 * 1024
NOTE_ROWS = 3
NOTE_COLUMNS = 15
NOTE_VALUES = LOGICAL_VALUES - {"Degree"}


class MessageFormatError(ValueError):
    """A rejected logical message, with a stable code and payload-free summary."""

    code = "invalid_message"
    category = "validation"

    def __init__(self):
        super().__init__("Expected a complete version-one 6 by 22 logical message.")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise MessageFormatError()
        result[key] = value
    return result


def _reject_constant(_value):
    raise MessageFormatError()


def _parse_document(text, error):
    if type(text) is not str or not text or len(text) > MAX_JSON_CHARACTERS:
        raise error()
    try:
        return json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except ValueError, RecursionError:
        raise error() from None


def _document_bits(document, rows, columns, error):
    if type(document) is not dict or set(document) != {"version", "rows", "columns", "bits"}:
        raise error()
    for field, expected in (("version", VERSION), ("rows", rows), ("columns", columns)):
        if type(document[field]) is not int or document[field] != expected:
            raise error()
    return document["bits"]


def _freeze_bits(bits, rows, columns, values, error):
    if not isinstance(bits, (tuple, list)) or len(bits) != rows:
        raise error()
    frozen = []
    for row in bits:
        if not isinstance(row, (tuple, list)) or len(row) != columns:
            raise error()
        if any(type(value) is not str or value not in values for value in row):
            raise error()
        frozen.append(tuple(row))
    return tuple(frozen)


@dataclass(frozen=True, slots=True, repr=False)
class LogicalMessage:
    """A complete, immutable board using exact ordinal logical value names."""

    bits: tuple[tuple[str, ...], ...]

    def __post_init__(self):
        object.__setattr__(
            self, "bits", _freeze_bits(self.bits, ROWS, COLUMNS, LOGICAL_VALUES, MessageFormatError)
        )

    @classmethod
    def blank(cls):
        """Create a new all-Blank board without shared mutable rows."""
        return cls(tuple(("Blank",) * COLUMNS for _ in range(ROWS)))

    @classmethod
    def from_json(cls, text):
        """Parse strict portable JSON without exposing rejected input in errors."""
        return cls.from_data(_parse_document(text, MessageFormatError))

    @classmethod
    def from_data(cls, document):
        """Validate a parsed logical object; JSON callers still reject duplicate keys."""
        return cls(_document_bits(document, ROWS, COLUMNS, MessageFormatError))

    def to_data(self):
        """Return detached portable rows without a JSON encode/decode round trip."""
        return {
            "version": VERSION,
            "rows": ROWS,
            "columns": COLUMNS,
            "bits": [list(row) for row in self.bits],
        }

    def to_json(self):
        """Serialize every position using logical names, never native codes."""
        return json.dumps(
            {"version": VERSION, "rows": ROWS, "columns": COLUMNS, "bits": self.bits},
            separators=(",", ":"),
            allow_nan=False,
        )


class NoteMessageFormatError(MessageFormatError):
    """Reject incomplete Note frames and values unsupported on Note."""

    def __init__(self):
        ValueError.__init__(self, "Expected a complete 3 by 15 logical Note message.")


@dataclass(frozen=True, slots=True, repr=False)
class NoteMessage:
    """One immutable Note frame in logical bit names, with Heart in place of Degree."""

    bits: tuple[tuple[str, ...], ...]

    def __post_init__(self):
        object.__setattr__(
            self,
            "bits",
            _freeze_bits(self.bits, NOTE_ROWS, NOTE_COLUMNS, NOTE_VALUES, NoteMessageFormatError),
        )

    @classmethod
    def blank(cls):
        """Create an all-Blank Note."""
        return cls(tuple(("Blank",) * NOTE_COLUMNS for _ in range(NOTE_ROWS)))

    @classmethod
    def from_json(cls, text):
        """Parse a portable Note frame, rejecting ambiguous and oversized documents."""
        return cls.from_data(_parse_document(text, NoteMessageFormatError))

    @classmethod
    def from_data(cls, document):
        """Validate a portable Note frame without accepting Flagship dimensions."""
        return cls(_document_bits(document, NOTE_ROWS, NOTE_COLUMNS, NoteMessageFormatError))

    def to_data(self):
        """Return detached portable rows of logical bit names."""
        return {
            "version": VERSION,
            "rows": NOTE_ROWS,
            "columns": NOTE_COLUMNS,
            "bits": [list(row) for row in self.bits],
        }

    def to_json(self):
        """Serialize a complete Note frame with logical bit names."""
        return json.dumps(self.to_data(), separators=(",", ":"), allow_nan=False)


def _board_frame_type(product):
    if product == "Flagship":
        return LogicalMessage
    if product == "Note":
        return NoteMessage
    raise ValueError("Unsupported board product.")


def decode_board_frame(product, text):
    """Decode a stored frame using its explicit product, independently of shape."""
    return _board_frame_type(product).from_json(text)


def validate_board_frame(product, document):
    """Validate a frame already parsed by its enclosing store."""
    return _board_frame_type(product).from_data(document)
