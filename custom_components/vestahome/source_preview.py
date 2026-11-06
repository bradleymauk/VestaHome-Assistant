"""Bounded, side-effect-free Advanced editor operations over existing compilers."""

import json

from .domain.formatting import TextFormattingError, format_text
from .domain.message import LogicalMessage, MessageFormatError
from .vbml import VbmlError, compile_vbml

MAX_SOURCE_CHARACTERS = 128 * 1024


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
    if type(request) is not dict or set(request) != {"mode", "source", "action"}:
        raise SourcePreviewError("invalid_source_request")
    mode, source, action = (request[key] for key in ("mode", "source", "action"))
    if (
        type(mode) is not str
        or mode not in ("text", "vbml", "logical_json")
        or type(action) is not str
        or action not in ("preview", "format", "compact", "repair")
        or type(source) is not str
    ):
        raise SourcePreviewError("invalid_source_request")
    if len(source) > MAX_SOURCE_CHARACTERS:
        raise SourcePreviewError("source_too_large")
    try:
        if action != "preview":
            if mode == "text":
                raise SourcePreviewError("source_action_unavailable")
            value = json.loads(
                _repair(source) if action == "repair" else source,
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
            if len(formatted) > MAX_SOURCE_CHARACTERS:
                raise SourcePreviewError("source_too_large")
            return {"source": formatted}
        if mode == "text":
            result = format_text(source)
            message, warnings = result.message, len(result.warnings)
        else:
            message = compile_vbml(source) if mode == "vbml" else LogicalMessage.from_json(source)
            warnings = 0
        return {"message": json.loads(message.to_json()), "warning_count": warnings}
    except TextFormattingError as error:
        raise SourcePreviewError(error.code) from None
    except VbmlError as error:
        raise SourcePreviewError(error.code) from None
    except (ValueError, RecursionError, OverflowError) as error:
        if isinstance(error, SourcePreviewError):
            raise
        raise SourcePreviewError(
            "invalid_logical_message" if isinstance(error, MessageFormatError) else "invalid_json"
        ) from None
