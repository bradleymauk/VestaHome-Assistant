"""Versioned logical Library names, independent of locale, database and UI."""

from ._library_names import MAXIMUM_UTF16_UNITS, ORDINAL_UPPER, TRIM_CODE_POINTS


class LibraryNameError(ValueError):
    """Safe validation failure without a rejected/private display name."""

    def __init__(self):
        super().__init__("invalid_library_name")


def trim_name(value):
    """Apply only the frozen Windows-compatible outer whitespace rule."""
    if type(value) is not str:
        raise LibraryNameError()
    start, end = 0, len(value)
    while start < end and ord(value[start]) in TRIM_CODE_POINTS:
        start += 1
    while end > start and ord(value[end - 1]) in TRIM_CODE_POINTS:
        end -= 1
    return value[start:end]


def normalize_name(value):
    """Retain display spelling within the shared well-formed UTF-16 limit."""
    name = trim_name(value)
    try:
        length = len(name.encode("utf-16-le")) // 2
    except UnicodeEncodeError:
        raise LibraryNameError() from None
    if not 1 <= length <= MAXIMUM_UTF16_UNITS:
        raise LibraryNameError()
    return name


def comparison_key(value):
    """Derive a stable ordinal-ignore-case key; never use it as display text."""
    name = normalize_name(value)
    return "".join(chr(ORDINAL_UPPER.get(ord(char), ord(char))) for char in name)


def restored_name(value, occupied):
    """Allocate a non-overwriting bounded recovery name without splitting scalars."""
    name = normalize_name(value)
    if comparison_key(name) not in occupied:
        return name
    for count in range(1, len(occupied) + 2):
        suffix = f" (restored {count})"
        budget = MAXIMUM_UTF16_UNITS - len(suffix)
        base, used = [], 0
        for char in name:
            size = 2 if ord(char) > 0xFFFF else 1
            if used + size > budget:
                break
            base.append(char)
            used += size
        candidate = "".join(base) + suffix
        if comparison_key(candidate) not in occupied:
            return candidate
    raise LibraryNameError()
