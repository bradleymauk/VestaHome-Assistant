"""Byte-bounded, explicitly continued details after all requested items authorize."""

import base64
import json
from itertools import groupby

from .domain.library import LibraryError
from .library_read_timing import encode_with


def encode_palette(message, *, allow_runs=False):
    """Pack an already-validated logical frame in first-use palette order."""
    palette = {}
    indices = bytes(
        palette.setdefault(value, len(palette)) for row in message["bits"] for value in row
    )
    cells = base64.b64encode(indices).decode("ascii")
    if allow_runs:
        runs = bytearray()
        for index, run in groupby(indices):
            runs.extend((sum(1 for _ in run), index))
        encoded = base64.b64encode(runs).decode("ascii")
        if len("palette-runs-v1runs") + len(encoded) < len("palette-v1cells") + len(cells):
            return {"format": "palette-runs-v1", "palette": list(palette), "runs": encoded}
    return {"format": "palette-v1", "palette": list(palette), "cells": cells}


def encode_page(generation, identities, read_entry, maximum, *, utf8=False):
    """Return the largest fitting ordered prefix; never omit the remaining suffix."""
    return encode_with(
        "get_boards", lambda: _select_page(generation, identities, read_entry, maximum, utf8)
    )


def _select_page(generation, identities, read_entry, maximum, utf8):
    def serialize(value):
        return json.dumps(value, ensure_ascii=not utf8, separators=(",", ":"))

    def size(value):
        return len(value.encode("utf-8")) if utf8 else len(value)

    head = '{"version":2,"result":{"generation":' + serialize(generation) + ',"entries":['
    separator, tail = '],"remaining_ids":[', "]}}"
    suffix = [serialize(identity) for identity in identities]
    suffix_size = sum(map(len, suffix)) + max(0, len(suffix) - 1)
    fixed_size = len(head) + len(separator) + len(tail)
    entries_size = 0
    entries = []
    for index, identity in enumerate(identities):
        entry = serialize(read_entry(identity))
        next_suffix_size = suffix_size - len(suffix[index]) - (index + 1 < len(suffix))
        next_entries_size = entries_size + size(entry) + bool(entries)
        if fixed_size + next_entries_size + next_suffix_size > maximum:
            break
        entries.append(entry)
        suffix_size, entries_size = next_suffix_size, next_entries_size
    if not entries:
        raise LibraryError("operation_too_large")
    return head + ",".join(entries) + separator + ",".join(suffix[len(entries) :]) + tail
