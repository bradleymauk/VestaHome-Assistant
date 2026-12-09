"""Bounded, side-effect-free Advanced editor operations over existing compilers."""

import json

from .domain.formatting import TextFormattingError, format_text
from .domain.message import LogicalMessage, MessageFormatError, NoteMessage
from .domain.templates import TemplateError, render_template
from .vbml import VbmlError, compile_vbml

MAX_SOURCE_CHARACTERS = 128 * 1024
MAX_JSON_DEPTH = 64


def _within_source_limit(source):
    # Match JavaScript/.NET UTF-16 length, including astral characters. This
    # check is bounded before parsing and does not transform the source.
    return len(source) <= MAX_SOURCE_CHARACTERS and (
        len(source) + sum(ord(char) > 0xFFFF for char in source) <= MAX_SOURCE_CHARACTERS
    )


def _json_depth(source):
    """Admission budget only; actual syntax/duplicates still belong to JSON."""
    depth, quoted, escaped = 0, False, False
    for char in source:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise SourcePreviewError("invalid_json")
        elif char in "]}":
            depth -= 1


class SourcePreviewError(ValueError):
    """Stable code only: source and parser exception payloads stay private."""


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SourcePreviewError("duplicate_json_member")
        result[key] = value
    return result


def _constant(_value):
    raise SourcePreviewError("invalid_json")


def _repair(source):
    """Remove only JSON comments and trailing commas, never guess missing syntax."""
    result = []
    index, quoted, escaped = 0, False, False
    while index < len(source):
        char = source[index]
        if quoted:
            result.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
            result.append(char)
        elif source.startswith("//", index):
            end = source.find("\n", index + 2)
            index = len(source) if end < 0 else end
            result.append("\n")
            continue
        elif source.startswith("/*", index):
            end = source.find("*/", index + 2)
            if end < 0:
                raise SourcePreviewError("invalid_json")
            result.append(" ")
            index = end + 2
            continue
        else:
            result.append(char)
        index += 1
    # A second string-aware pass sees through comments removed above.
    source = "".join(result)
    result, quoted, escaped = [], False, False
    for index, char in enumerate(source):
        if not quoted and char == ",":
            following = index + 1
            while following < len(source) and source[following] in " \t\r\n":
                following += 1
            if following < len(source) and source[following] in "}]":
                continue
        result.append(char)
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
    return "".join(result)


def preview_source(request):
    """Return logical preview or conservative JSON formatting; never publish/store."""
    required = {"mode", "source", "action"}
    optional = {"product", "text_options", "template_data"}
    if type(request) is not dict or not required <= request.keys() <= required | optional:
        raise SourcePreviewError("invalid_source_request")
    mode, source, action = (request[key] for key in ("mode", "source", "action"))
    product = request.get("product", "Flagship")
    if (
        type(mode) is not str
        or mode not in ("text", "vbml", "template", "logical_json")
        or type(action) is not str
        or action not in ("preview", "format", "compact", "repair")
        or type(source) is not str
        or product not in ("Flagship", "Note")
    ):
        raise SourcePreviewError("invalid_source_request")
    if not _within_source_limit(source):
        raise SourcePreviewError("source_too_large")
    has_template_data = "template_data" in request
    if has_template_data != (mode == "template"):
        raise SourcePreviewError("invalid_source_request")
    if has_template_data:
        template_data = request["template_data"]
        if type(template_data) is not str:
            raise SourcePreviewError("invalid_source_request")
        if not _within_source_limit(template_data):
            raise SourcePreviewError("source_too_large")
    options = request.get(
        "text_options",
        dict(
            horizontal_alignment="Center",
            vertical_alignment="Center",
            unsupported_character_policy="AutoReplace",
        ),
    )
    allowed = dict(
        horizontal_alignment=("Left", "Center", "Right"),
        vertical_alignment=("Top", "Center", "Bottom"),
        unsupported_character_policy=("AutoReplace", "Reject"),
    )
    if (
        type(options) is not dict
        or set(options) != set(allowed)
        or any(
            type(options[key]) is not str or options[key] not in choices
            for key, choices in allowed.items()
        )
        or "text_options" in request
        and mode not in ("text", "template")
    ):
        raise SourcePreviewError("invalid_source_request")
    try:
        if action != "preview":
            if mode in ("text", "template"):
                raise SourcePreviewError("source_action_unavailable")
            parsing_source = _repair(source) if action == "repair" else source
            _json_depth(parsing_source)
            value = json.loads(
                parsing_source,
                object_pairs_hook=_unique,
                parse_constant=_constant,
            )
            formatted = json.dumps(
                value,
                ensure_ascii=True,
                allow_nan=False,
                indent=None if action == "compact" else 2,
                separators=(",", ":") if action == "compact" else None,
            )
            if not _within_source_limit(formatted):
                raise SourcePreviewError("source_too_large")
            return {"source": formatted}
        if mode in ("text", "template"):
            if mode == "template":
                _json_depth(template_data)
                values = json.loads(
                    template_data, object_pairs_hook=_unique, parse_constant=_constant
                )
                source = render_template(source, values)
                if not _within_source_limit(source):
                    raise SourcePreviewError("source_too_large")
            result = format_text(source, product=product, **options)
            message, warnings = result.message, len(result.warnings)
        else:
            _json_depth(source)
            frame_type = NoteMessage if product == "Note" else LogicalMessage
            message = (
                compile_vbml(source, note=product == "Note")
                if mode == "vbml"
                else frame_type.from_json(source)
            )
            warnings = 0
        return {"message": json.loads(message.to_json()), "warning_count": warnings}
    except (TemplateError, TextFormattingError) as error:
        raise SourcePreviewError(error.code) from None
    except VbmlError as error:
        raise SourcePreviewError(error.code) from None
    except (ValueError, RecursionError, OverflowError) as error:
        if isinstance(error, SourcePreviewError):
            raise
        raise SourcePreviewError(
            "invalid_logical_message" if isinstance(error, MessageFormatError) else "invalid_json"
        ) from None
