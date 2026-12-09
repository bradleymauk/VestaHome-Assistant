"""Pure logical text composition; no native codes, I/O, HA or implicit truncation."""

from dataclasses import dataclass
from types import MappingProxyType

from .message import NOTE_COLUMNS, NOTE_ROWS, LogicalMessage, NoteMessage
from .values import COLUMNS, ROWS

MAX_TEXT_CHARACTERS = 128 * 1024
_TEXT_VALUES = MappingProxyType(
    {
        **{letter: letter for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"},
        **dict(
            zip(
                "0123456789",
                ("Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"),
                strict=True,
            )
        ),
        " ": "Blank",
        "!": "ExclamationMark",
        "@": "At",
        "#": "Pound",
        "$": "Dollar",
        "(": "LeftParenthesis",
        ")": "RightParenthesis",
        "-": "Hyphen",
        "+": "Plus",
        "&": "Ampersand",
        "=": "Equal",
        ";": "Semicolon",
        ":": "Colon",
        "'": "SingleQuote",
        '"': "DoubleQuote",
        "%": "Percent",
        ",": "Comma",
        ".": "Period",
        "/": "Slash",
        "?": "QuestionMark",
        "*": "Degree",
        "°": "Degree",
    }
)


class TextFormattingError(ValueError):
    """Stable source-aware failure without including private input in messages."""

    def __init__(self, code: str, source_index: int | None = None):
        self.code = code
        self.source_index = source_index
        self.category = {
            "unsupported_character": "unsupported character",
            "text_overflow": "overflow",
        }.get(code, "validation")
        super().__init__(code)


@dataclass(frozen=True, slots=True, repr=False)
class ReplacementWarning:
    """Source text is intentionally available to the caller, never in repr/logs."""

    source_index: int
    source_text: str
    replacement_character: str = "?"


@dataclass(frozen=True, slots=True, repr=False)
class FormattingResult:
    """Complete immutable message and ordered source-replacement warnings."""

    message: LogicalMessage | NoteMessage
    warnings: tuple[ReplacementWarning, ...]


_NOTE_TEXT_VALUES = MappingProxyType(
    {key: value for key, value in _TEXT_VALUES.items() if value != "Degree"}
    | {"*": "Heart", "♥": "Heart"}
)


def _normalize(text, policy, values):
    normalized, warnings = [], []
    position = source_index = 0
    while position < len(text):
        character = text[position]
        consumed, units = 1, 2 if ord(character) > 0xFFFF else 1
        if character == "\r":
            consumed = 2 if text[position : position + 2] == "\r\n" else 1
            units = consumed
            character = "\n"
        elif (
            0xD800 <= ord(character) <= 0xDBFF
            and position + 1 < len(text)
            and 0xDC00 <= ord(text[position + 1]) <= 0xDFFF
        ):
            character = chr(
                0x10000 + ((ord(character) - 0xD800) << 10) + ord(text[position + 1]) - 0xDC00
            )
            consumed = units = 2
        # Python full casing can expand one scalar (e.g. sharp-S) into multiple
        # cells. .NET invariant char casing never expands or maps dotless-i to I.
        candidate = _uppercase_character(character)
        if candidate == "\t":
            candidate = " "
        if candidate == "\n" or candidate in values:
            normalized.append(candidate)
        elif policy == "Reject":
            raise TextFormattingError("unsupported_character", source_index)
        else:
            normalized.append("?")
            warnings.append(ReplacementWarning(source_index, character))
        position += consumed
        source_index += units
    return "".join(normalized), tuple(warnings)


def _uppercase_character(character):
    return character.upper() if character != "\u0131" else character


def parse_text_character(character: str) -> str:
    """Convert one supported glyph to a logical value, without native codes.

    Unlike composition, this does not interpret line breaks or tabs as layout.
    """
    if type(character) is not str or len(character) != 1:
        raise TextFormattingError("invalid_text_input")
    value = _TEXT_VALUES.get(_uppercase_character(character))
    if value is None:
        raise TextFormattingError("unsupported_character", 0)
    return value


def _wrap(text, rows, columns):
    lines = []
    for explicit_line in text.split("\n"):
        remaining = explicit_line.strip(" ")
        while len(remaining) > columns:
            break_at = remaining.rfind(" ", 1, columns + 1)
            if break_at <= 0:
                break_at = columns
            lines.append(remaining[:break_at].rstrip(" "))
            if len(lines) > rows:
                raise TextFormattingError("text_overflow")
            remaining = remaining[break_at:].lstrip(" ")
        lines.append(remaining)
        if len(lines) > rows:
            raise TextFormattingError("text_overflow")
    return lines


def format_text(
    text: str,
    *,
    horizontal_alignment: str = "Left",
    vertical_alignment: str = "Top",
    unsupported_character_policy: str = "AutoReplace",
    product: str = "Flagship",
) -> FormattingResult:
    """Compile a complete logical frame or raise a source-aware failure.

    Replacements contain original text and zero-based UTF-16 offsets. Alignment
    and policy names are exact shared-contract names, not translated UI strings.
    """
    if type(text) is not str or len(text) > MAX_TEXT_CHARACTERS:
        raise TextFormattingError("invalid_text_input")
    for value, choices in (
        (horizontal_alignment, ("Left", "Center", "Right")),
        (vertical_alignment, ("Top", "Center", "Bottom")),
        (unsupported_character_policy, ("AutoReplace", "Reject")),
    ):
        if type(value) is not str or value not in choices:
            raise TextFormattingError("invalid_formatting_options")
    if product == "Note":
        rows, columns, values, message_type = (
            NOTE_ROWS,
            NOTE_COLUMNS,
            _NOTE_TEXT_VALUES,
            NoteMessage,
        )
    elif product == "Flagship":
        rows, columns, values, message_type = ROWS, COLUMNS, _TEXT_VALUES, LogicalMessage
    else:
        raise TextFormattingError("invalid_formatting_options")
    normalized, warnings = _normalize(text, unsupported_character_policy, values)
    lines = _wrap(normalized, rows, columns)
    first_row = {"Top": 0, "Center": (rows - len(lines)) // 2, "Bottom": rows - len(lines)}[
        vertical_alignment
    ]
    bits = [["Blank"] * columns for _ in range(rows)]
    for index, line in enumerate(lines):
        first_column = {
            "Left": 0,
            "Center": (columns - len(line)) // 2,
            "Right": columns - len(line),
        }[horizontal_alignment]
        for column, character in enumerate(line, first_column):
            bits[first_row + index][column] = values[character]
    return FormattingResult(message_type(bits), warnings)
