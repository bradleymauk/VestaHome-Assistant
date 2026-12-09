"""Private VBML syntax adapter returning only complete logical messages."""

import json
import re

from ._native_values import VBML_VALUES
from .domain.formatting import TextFormattingError, parse_text_character
from .domain.message import NOTE_COLUMNS, NOTE_ROWS, LogicalMessage, NoteMessage
from .domain.values import COLUMNS, ROWS

MAX_VBML_CHARACTERS = 128 * 1024
_PROP = re.compile(r"\{\{([A-Za-z][A-Za-z0-9_.-]*)\}\}")
_CODE = re.compile(r"\{([0-9]{1,3})\}")


class VbmlError(ValueError):
    """Typed payload-free compilation failure with a JSON source path."""

    category = "VBML/markup"

    def __init__(self, code, path="$"):
        self.code, self.path = code, path
        super().__init__(code)


def _object(value, path):
    if type(value) is not dict:
        raise VbmlError("vbml_shape", path)
    return value


def _integer(style, name, fallback, path):
    value = style.get(name, fallback)
    if type(value) is not int or not -(2**31) <= value < 2**31:
        raise VbmlError("vbml_number", path + "." + name)
    return value


def _native(value, path, note):
    if type(value) is not int or value not in VBML_VALUES:
        raise VbmlError("vbml_character_code", path)
    logical = VBML_VALUES[value]
    return "Heart" if note and logical == "Degree" else logical


def _unique(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise VbmlError("vbml_json")
        result[name] = value
    return result


def _reject_constant(value):
    raise ValueError()


def _raw(raw, width, height, path, note):
    if type(raw) is not list:
        raise VbmlError("vbml_raw", path)
    if len(raw) > height:
        raise VbmlError("vbml_overflow", path)
    rows = []
    for index, row in enumerate(raw):
        row_path = f"{path}[{index}]"
        if type(row) is not list:
            raise VbmlError("vbml_raw", row_path)
        if len(row) > width:
            raise VbmlError("vbml_overflow", row_path)
        rows.append(
            [_native(value, f"{row_path}[{column}]", note) for column, value in enumerate(row)]
        )
    return rows


def _wrap(tokens, width, height, path):
    lines, word = [[]], []

    def new_line():
        lines.append([])
        if len(lines) > height:
            raise VbmlError("vbml_overflow", path)

    def flush():
        offset = 0
        while offset < len(word):
            line = lines[-1]
            separator = int(bool(line))
            available = width - len(line) - separator
            if available <= 0 or (len(word) - offset > available and line):
                new_line()
                continue
            if separator:
                line.append("Blank")
            take = min(width - len(line), len(word) - offset)
            line.extend(word[offset : offset + take])
            offset += take
            if offset < len(word):
                new_line()
        word.clear()

    for token in tokens:
        if token is None:
            flush()
            new_line()
        elif token == "Blank":
            flush()
        else:
            word.append(token)
    flush()
    return lines


def _template(component, props, style, width, height, path, note):
    text = component.get("template")
    if type(text) is not str:
        raise VbmlError("vbml_template", path)
    text_path = path + ".template"
    length = 0

    def prop(match):
        nonlocal length
        if match[1] not in props:
            raise VbmlError("vbml_prop_missing", text_path)
        length += len(props[match[1]])
        if length > MAX_VBML_CHARACTERS:
            raise VbmlError("vbml_limit", text_path)
        return props[match[1]]

    text = _PROP.sub(prop, text)
    if len(text) > MAX_VBML_CHARACTERS:
        raise VbmlError("vbml_limit", text_path)
    if note:
        text = text.replace("❤️", "♥")
    tokens, cursor = [], 0

    def plain(text):
        for character in text:
            if character == "\n":
                tokens.append(None)
            elif note and character in "♥°":
                tokens.append("Heart")
            else:
                try:
                    tokens.append(
                        "Blank" if character in "\r\t" else parse_text_character(character)
                    )
                except TextFormattingError:
                    raise VbmlError("vbml_character", text_path) from None

    for match in _CODE.finditer(text):
        plain(text[cursor : match.start()])
        tokens.append(_native(int(match[1]), text_path, note))
        cursor = match.end()
    plain(text[cursor:])
    justify, align = style.get("justify", "left"), style.get("align", "top")
    for field, value in (("justify", justify), ("align", align)):
        if type(value) is not str:
            raise VbmlError("vbml_string", path + ".style." + field)
    lines = _wrap(tokens, width, height, path)
    if align not in ("top", "center", "bottom", "justified"):
        raise VbmlError("vbml_align", path + ".style.align")
    if justify not in ("left", "center", "right", "justified"):
        raise VbmlError("vbml_justify", path + ".style.justify")
    unused = height - len(lines)
    top = {"top": 0, "center": unused // 2, "bottom": unused, "justified": (unused + 1) // 2}[align]
    inset = (width - max(map(len, lines))) // 2
    result = [["Blank"] * width for _ in range(height)]
    for row, line in enumerate(lines):
        left = {
            "left": 0,
            "center": (width - len(line)) // 2,
            "right": width - len(line),
            "justified": inset,
        }[justify]
        result[top + row][left : left + len(line)] = line
    return result


def compile_vbml(text: str, *, note: bool = False) -> LogicalMessage | NoteMessage:
    """Compile the reviewed subset locally for the requested board geometry."""
    rows, columns = (NOTE_ROWS, NOTE_COLUMNS) if note else (ROWS, COLUMNS)
    try:
        if type(text) is not str or len(text) > MAX_VBML_CHARACTERS:
            raise ValueError()
        root = json.loads(
            text,
            object_pairs_hook=_unique,
            parse_constant=_reject_constant,
        )
    except ValueError, RecursionError:
        raise VbmlError("vbml_json") from None
    _object(root, "$")
    style = _object(root.get("style", {}), "$.style")
    if (
        _integer(style, "height", ROWS, "$.style") != rows
        or _integer(style, "width", COLUMNS, "$.style") != columns
    ):
        raise VbmlError("vbml_dimensions", "$.style")
    props = _object(root.get("props", {}), "$.props")
    for key, value in props.items():
        if type(value) is not str:
            raise VbmlError("vbml_prop", "$.props." + key)
    components = root.get("components")
    if type(components) is not list or not components:
        raise VbmlError("vbml_components", "$.components")
    if len(components) > 128:
        raise VbmlError("vbml_limit", "$.components")
    relative, absolute = [], []
    for index, component in enumerate(components):
        path = f"$.components[{index}]"
        _object(component, path)
        style = component.get("style", {})
        if type(style) is not dict:
            raise VbmlError("vbml_style", path + ".style")
        (absolute if "absolutePosition" in style else relative).append((component, style, path))
    bits = [["Blank"] * columns for _ in range(rows)]
    flow_x = flow_y = flow_height = 0
    for component, style, path in relative + absolute:
        width = _integer(style, "width", columns, path + ".style")
        is_absolute = "absolutePosition" in style
        if is_absolute:
            position = _object(style["absolutePosition"], path + ".style.absolutePosition")
            x = _integer(position, "x", 0, path + ".style.absolutePosition")
            y = _integer(position, "y", 0, path + ".style.absolutePosition")
        else:
            if flow_x + width > columns:
                flow_y, flow_x, flow_height = flow_y + flow_height, 0, 0
            x, y = flow_x, flow_y
        height = _integer(style, "height", rows - y, path + ".style")
        if width <= 0 or height <= 0 or x < 0 or y < 0 or x + width > columns or y + height > rows:
            raise VbmlError("vbml_bounds", path + ".style")
        content = (
            _raw(component["rawCharacters"], width, height, path + ".rawCharacters", note)
            if "rawCharacters" in component
            else _template(component, props, style, width, height, path, note)
        )
        for row in range(height):
            for column in range(width):
                bits[y + row][x + column] = (
                    content[row][column]
                    if row < len(content) and column < len(content[row])
                    else "Blank"
                )
        if not is_absolute:
            flow_x += width
            flow_height = max(flow_height, height)
    return (NoteMessage if note else LogicalMessage)(bits)
