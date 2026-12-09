"""Versioned logical Library names, independent of locale, database and UI."""

from ._library_names import MAXIMUM_UTF16_UNITS, ORDINAL_UPPER, TRIM_CODE_POINTS


class LibraryNameError(ValueError):
    """Safe validation failure without a rejected/private display name."""

    def __init__(self):
        super().__init__("invalid_library_name")


def trim_name(value: object) -> str:
    """Apply only the frozen Windows-compatible outer whitespace rule."""
    if type(value) is not str:
        raise LibraryNameError()
    start, end = 0, len(value)
    while start < end and ord(value[start]) in TRIM_CODE_POINTS:
        start += 1
    while end > start and ord(value[end - 1]) in TRIM_CODE_POINTS:
        end -= 1
    return value[start:end]


def normalize_name(value: object) -> str:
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
    # Translate with the same frozen ordinal table in C rather than calling
    # Python once per scalar during each full Library admission. Missing keys
    # retain their original scalar; this is not Unicode/locale uppercasing.
    return name.translate(ORDINAL_UPPER)


def saved_board_name(value):
    """Admit a new saved-board name without invalidating retained read data."""
    name = normalize_name(value)
    if comparison_key(name) == "BLANK":
        from .library import LibraryError

        raise LibraryError("protected_name")
    return name


def mutable_board_identity(identity):
    """The Rotation-only blank source can never become an ordinary stored board."""
    from .rotation_sources import is_blank_source

    if is_blank_source(identity):
        from .library import LibraryError

        raise LibraryError("protected_name")
    return identity


def restored_name(value, occupied):
    """Allocate a non-overwriting bounded recovery name without splitting scalars."""
    return recovery_name(value, lambda key: key in occupied, len(occupied))


def revised_name(value, is_occupied, occupied_count):
    """Keep an active replacement under a unique scalar-safe revised name."""
    name = normalize_name(value)
    if type(occupied_count) is not int or occupied_count < 0:
        raise LibraryNameError()
    for number in range(1, occupied_count + 2):
        suffix = " - revised" if number == 1 else f" - revised {number}"
        budget, used, base = MAXIMUM_UTF16_UNITS - len(suffix), 0, []
        for char in name:
            size = 2 if ord(char) > 0xFFFF else 1
            if used + size > budget:
                break
            base.append(char)
            used += size
        candidate = "".join(base) + suffix
        if not is_occupied(comparison_key(candidate)):
            return candidate
    raise LibraryNameError()


MAX_NAME_PROBE_KEYS = 64


def recovery_candidates(value, occupied_count, *, start=1):
    """Yield the bounded, scalar-safe recovery order without retaining a namespace."""
    if type(occupied_count) is not int or occupied_count < 0:
        raise LibraryNameError()
    if type(start) is not int or not 1 <= start <= occupied_count + 2:
        raise LibraryNameError()
    name = normalize_name(value)
    yield name
    for count in range(start, occupied_count + 2):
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
        yield candidate


def recovery_name(value, is_occupied, occupied_count):
    """Use indexed namespace probes without materializing every stored name."""
    for candidate in recovery_candidates(value, occupied_count):
        if not is_occupied(comparison_key(candidate)):
            return candidate
    raise LibraryNameError()
