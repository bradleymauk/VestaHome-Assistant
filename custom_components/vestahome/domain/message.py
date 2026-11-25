"""Immutable logical messages; native API codes are not part of this API."""

import json
from dataclasses import dataclass

from .values import COLUMNS, LOGICAL_VALUES, ROWS, VERSION

MAX_JSON_CHARACTERS = 128 * 1024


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


@dataclass(frozen=True, slots=True, repr=False)
class LogicalMessage:
    """A complete, immutable board using exact ordinal logical value names."""

    bits: tuple[tuple[str, ...], ...]

    def __post_init__(self):
        if not isinstance(self.bits, (tuple, list)) or len(self.bits) != ROWS:
            raise MessageFormatError()
        rows = []
        for row in self.bits:
            if not isinstance(row, (tuple, list)) or len(row) != COLUMNS:
                raise MessageFormatError()
            if any(type(value) is not str or value not in LOGICAL_VALUES for value in row):
                raise MessageFormatError()
            rows.append(tuple(row))
        object.__setattr__(self, "bits", tuple(rows))

    @classmethod
    def blank(cls):
        """Create a new all-Blank board without shared mutable rows."""
        return cls(tuple(("Blank",) * COLUMNS for _ in range(ROWS)))

    @classmethod
    def from_json(cls, text):
        """Parse strict portable JSON without exposing rejected input in errors."""
        if type(text) is not str or not text or len(text) > MAX_JSON_CHARACTERS:
            raise MessageFormatError()
        try:
            document = json.loads(
                text, object_pairs_hook=_unique_object, parse_constant=_reject_constant
            )
        except ValueError, RecursionError:
            raise MessageFormatError() from None
        return cls.from_data(document)

    @classmethod
    def from_data(cls, document):
        """Validate a parsed logical object; JSON callers still reject duplicate keys."""
        if type(document) is not dict or set(document) != {"version", "rows", "columns", "bits"}:
            raise MessageFormatError()
        for field, expected in (("version", VERSION), ("rows", ROWS), ("columns", COLUMNS)):
            if type(document[field]) is not int or document[field] != expected:
                raise MessageFormatError()
        return cls(document["bits"])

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
