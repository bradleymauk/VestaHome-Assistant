"""Byte-bounded, explicitly continued details after all requested items authorize."""

import json

from .domain.library import LibraryError
from .library_read_timing import encode_with


def encode_page(result, identities, maximum):
    """Return the largest fitting ordered prefix; never omit the remaining suffix."""
    return encode_with("get_boards", lambda: _select_page(result, identities, maximum))


def _select_page(result, identities, maximum):
    entries = result["entries"]

    def page(count):
        return dict(
            generation=result["generation"],
            entries=entries[:count],
            remaining_ids=identities[count:],
        )

    def serialize(value):
        # Exactly the existing ASCII wire encoding, including its outer envelope.
        return json.dumps(dict(version=2, result=value), ensure_ascii=True, separators=(",", ":"))

    selected = serialize(page(len(entries)))
    if len(selected) > maximum:
        selected = None
        lower, upper = 1, len(entries) - 1
        while lower <= upper:
            count = (lower + upper) // 2
            candidate = serialize(page(count))
            if len(candidate) <= maximum:
                selected, lower = candidate, count + 1
            else:
                upper = count - 1
        if selected is None:
            raise LibraryError("operation_too_large")
    return selected
