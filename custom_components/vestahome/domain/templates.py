"""Bounded non-executable variables and non-nested conditional blocks."""

import re

MAX_TEMPLATE_CHARACTERS = 128 * 1024
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*\Z")


def _tokens(text):
    cursor = 0
    while cursor < len(text):
        start = text.find("{{", cursor)
        if start < 0:
            if "}}" in text[cursor:]:
                raise TemplateError("template_syntax")
            return
        if "}}" in text[cursor:start]:
            raise TemplateError("template_syntax")
        end = text.find("}}", start + 2)
        if end < 0:
            raise TemplateError("template_syntax")
        yield start, end + 2, text[start + 2 : end]
        cursor = end + 2


class TemplateError(ValueError):
    """Stable template failure with no private template, name or value in text."""

    category = "template"

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def render_template(template: str, values: dict[str, str | None]) -> str:
    """Render one pass only; inserted values never become executable template syntax."""
    if (
        type(template) is not str
        or len(template) > MAX_TEMPLATE_CHARACTERS
        or type(values) is not dict
    ):
        raise TemplateError("template_input")
    if len(values) > 4096 or any(
        type(key) is not str or (value is not None and type(value) is not str)
        for key, value in values.items()
    ):
        raise TemplateError("template_data")
    if sum(len(key) + len(value or "") for key, value in values.items()) > MAX_TEMPLATE_CHARACTERS:
        raise TemplateError("template_limit")
    parts, length = [], 0
    conditional = None
    selected = True
    cursor = 0

    def append(text):
        nonlocal length
        if selected:
            length += len(text)
            if length > MAX_TEMPLATE_CHARACTERS:
                raise TemplateError("template_limit")
            parts.append(text)

    for start, end, token in _tokens(template):
        append(template[cursor:start])
        if token.startswith("#if"):
            name = token[3:].lstrip()
            if conditional is not None or not token[3:4].isspace() or not _NAME.fullmatch(name):
                raise TemplateError("template_syntax")
            value = values.get(name)
            truthy = (
                value is not None
                and bool(value.strip())
                and value.lower() != "false"
                and value != "0"
            )
            conditional = (truthy, False)
            selected = truthy
        elif token == "else":
            if conditional is None or conditional[1]:
                raise TemplateError("template_syntax")
            conditional = (conditional[0], True)
            selected = not conditional[0]
        elif token == "/if":
            if conditional is None:
                raise TemplateError("template_syntax")
            conditional = None
            selected = True
        elif not _NAME.fullmatch(token):
            raise TemplateError("template_syntax")
        elif selected:
            if token not in values:
                raise TemplateError("template_variable_missing")
            append(values[token] or "")
        cursor = end
    append(template[cursor:])
    if conditional is not None or "{{" in template[cursor:] or "}}" in template[cursor:]:
        raise TemplateError("template_syntax")
    return "".join(parts)
