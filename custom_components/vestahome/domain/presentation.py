"""Logical typing metadata shared by authenticated UI and offline review tooling."""

from typing import TypedDict

from ._library_names import MAXIMUM_UTF16_UNITS, ORDINAL_UPPER, SAVED_CATEGORY_ID, TRIM_CODE_POINTS
from .animation import forward_sequence
from .formatting import TextFormattingError, parse_text_character
from .values import COLUMNS, LOGICAL_VALUES, ROWS


class TypingMetadata(TypedDict):
    glyphs: dict[str, str]
    display: dict[str, str]
    logical_values: list[str]
    rows: int
    columns: int
    preview_order: list[str]


class LibraryNamesMetadata(TypedDict):
    maximumUtf16Units: int
    trimCodePoints: list[int]
    ordinalUpperPairs: list[tuple[int, int]]
    savedCategoryId: str


class WorkspaceMetadata(TypingMetadata):
    library_names: LibraryNamesMetadata


def typing_metadata() -> TypingMetadata:
    """Return bounded character/display names without native protocol values."""
    glyphs: dict[str, str] = {}
    display: dict[str, str] = {}
    for char in [*(chr(i) for i in range(32, 127)), "°", "ſ"]:
        try:
            value = parse_text_character(char)
        except TextFormattingError:
            continue
        glyphs[char] = value
        display.setdefault(value, char)
    display["Degree"] = "°"
    display["Heart"] = "♥"
    return {
        "glyphs": glyphs,
        "display": display,
        "logical_values": sorted(LOGICAL_VALUES),
        "rows": ROWS,
        "columns": COLUMNS,
        "preview_order": ["A", *forward_sequence("A", "Violet")],
    }


def workspace_metadata() -> WorkspaceMetadata:
    """Logical editor/naming metadata shared by authenticated UI and review tools."""
    return {
        **typing_metadata(),
        "library_names": {
            "maximumUtf16Units": MAXIMUM_UTF16_UNITS,
            "trimCodePoints": sorted(TRIM_CODE_POINTS),
            "ordinalUpperPairs": sorted(ORDINAL_UPPER.items()),
            "savedCategoryId": SAVED_CATEGORY_ID,
        },
    }


def review_metadata() -> WorkspaceMetadata:
    """Keep review tooling on the same metadata, never a fake production backend."""
    return workspace_metadata()
