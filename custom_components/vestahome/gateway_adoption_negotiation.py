"""Strict adoption compatibility metadata; never approval, storage or a reservation."""

import json
import re
from dataclasses import dataclass

from ._adoption_contract import CONTRACT_SHA256, VERSION
from .domain.library import _identity
from .gateway_pairing_json import _constant, _pairs, validate_scalars
from .library_wire import fields

MAX_BYTES = 4096


@dataclass(frozen=True, slots=True, repr=False)
class Negotiation:
    request: str
    versions: tuple[int, ...]
    contract: str


def _document(data):
    if type(data) is not bytes or not 1 <= len(data) <= MAX_BYTES:
        raise ValueError()
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    validate_scalars(value)
    if type(value.get("version")) is not int or value["version"] != 1:
        raise ValueError()
    return value


def read_request(data):
    try:
        value = _document(data)
        fields(value, {"version", "kind", "request", "versions", "contract"})
        if value["kind"] != "library-adoption-negotiate":
            raise ValueError()
        _identity(value["request"])
        versions = value["versions"]
        if (
            type(versions) is not list
            or not 1 <= len(versions) <= 8
            or any(
                type(version) is not int or not 1 <= version <= 2**31 - 1 for version in versions
            )
            or versions != sorted(set(versions))
        ):
            raise ValueError()
        if (
            type(value["contract"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", value["contract"]) is None
        ):
            raise ValueError()
        return Negotiation(value["request"], tuple(versions), value["contract"])
    except ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError:
        return None


def read_response(data, original):
    if type(original) is not Negotiation:
        return None
    try:
        value = _document(data)
        fields(value, {"version", "kind", "request", "status", "selected", "contract"})
        if value["kind"] != "library-adoption-capabilities" or value["request"] != original.request:
            raise ValueError()
        status = value["status"]
        if status in ("unsupported", "incompatible"):
            if value["selected"] is not None or value["contract"] is not None:
                raise ValueError()
        elif (
            status != "supported"
            or type(value["selected"]) is not int
            or value["selected"] != VERSION
            or VERSION not in original.versions
            or value["contract"] != CONTRACT_SHA256
            or original.contract != CONTRACT_SHA256
        ):
            raise ValueError()
        return status
    except ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError:
        return None


def response(original, *, configured):
    status = (
        "unsupported"
        if not configured
        else "supported"
        if VERSION in original.versions and original.contract == CONTRACT_SHA256
        else "incompatible"
    )
    data = json.dumps(
        {
            "version": 1,
            "kind": "library-adoption-capabilities",
            "request": original.request,
            "status": status,
            "selected": VERSION if status == "supported" else None,
            "contract": CONTRACT_SHA256 if status == "supported" else None,
        },
        separators=(",", ":"),
    ).encode()
    if read_response(data, original) is None:
        raise ValueError()
    return data, status
