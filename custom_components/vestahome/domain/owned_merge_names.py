"""Automatic import names; caller owns namespace and atomic uniqueness checks."""

import unicodedata

from .library_names import LibraryNameError, comparison_key, normalize_name, trim_name


def _validate(value, maximum):
    value = trim_name(value)
    try:
        valid = 1 <= len(value.encode("utf-16-le")) // 2 <= maximum
    except UnicodeEncodeError:
        valid = False
    if not valid or any(unicodedata.category(char) == "Cc" for char in value):
        raise LibraryNameError()
    return value


def _prefix(value, budget):
    used, result = 0, []
    for char in value:
        units = 2 if ord(char) > 0xFFFF else 1
        if used + units > budget:
            break
        result.append(char)
        used += units
    return "".join(result)


def allocate(name, author, is_occupied, occupied_count):
    name = _validate(name, 80)
    if not is_occupied(comparison_key(name)):
        return name
    author = "Unknown author" if author is None or not trim_name(author) else _validate(author, 100)
    first_units = 2 if ord(name[0]) > 0xFFFF else 1
    for number in range(1, occupied_count + 3):
        counter = "" if number == 1 else f" ({number})"
        suffix = " - " + _prefix(author, 80 - first_units - 3 - len(counter)) + counter
        candidate = _prefix(name, 80 - len(suffix.encode("utf-16-le")) // 2) + suffix
        if not is_occupied(comparison_key(candidate)):
            return normalize_name(candidate)
    raise LibraryNameError()
