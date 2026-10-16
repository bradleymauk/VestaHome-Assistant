"""Logical typing metadata shared by authenticated UI and offline review tooling."""

from .animation import forward_sequence
from .formatting import TextFormattingError, parse_text_character
from .values import COLUMNS, LOGICAL_VALUES, ROWS


def typing_metadata():
    """Return bounded character/display names without native protocol values."""
    glyphs, display = {}, {}
    for char in [*(chr(i) for i in range(32, 127)), "°", "ſ"]:
        try:
            value = parse_text_character(char)
        except TextFormattingError:
            continue
        glyphs[char] = value
        display.setdefault(value, char)
    display["Degree"] = "°"
    return {
        "glyphs": glyphs,
        "display": display,
        "logical_values": sorted(LOGICAL_VALUES),
        "rows": ROWS,
        "columns": COLUMNS,
        "preview_order": ["A", *forward_sequence("A", "Violet")],
    }
