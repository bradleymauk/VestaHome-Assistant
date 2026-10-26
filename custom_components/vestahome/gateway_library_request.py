"""Strict read-only candidate metadata; never a principal or content write."""

import json
from dataclasses import dataclass

from .domain.library import LibraryError
from .gateway_library_portable import PortableReadRequest
from .gateway_library_response import _scalars
from .gateway_pairing_json import _constant, _pairs
from .gateway_snapshot_stamp import decode

MAX_BYTES = 4096


@dataclass(frozen=True, slots=True, repr=False)
class LibraryRequest:
    page: PortableReadRequest
    stamp: object


def read_request(data):
    """Admit exact original bytes, including duplicate and Unicode rejection."""
    if type(data) is not bytes or not 1 <= len(data) <= MAX_BYTES:
        return None
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        _scalars(value)
        if (
            type(value) is not dict
            or set(value) != {"version", "kind", "request", "page", "after", "stamp"}
            or type(value["version"]) is not int
            or value["version"] != 1
            or value["kind"] != "library-read"
        ):
            return None
        page = PortableReadRequest(value["request"], value["page"], value["after"])
        stamp = None if value["stamp"] is None else decode(json.dumps(value["stamp"]).encode())
        if value["stamp"] is not None and stamp is None:
            return None
        if stamp is None and (page.kind != "categories" or page.after is not None):
            return None
        return LibraryRequest(page, stamp)
    except ValueError, TypeError, UnicodeError, RecursionError, LibraryError:
        return None
