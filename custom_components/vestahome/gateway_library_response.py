"""Independent response-v1 validator. Parsing proves neither authority nor cache completeness."""

import json
import re
from datetime import datetime

from .domain.library import _identity
from .domain.library_names import normalize_name
from .domain.message import LogicalMessage
from .gateway_snapshot_stamp import decode

MAX_BYTES = 256 * 1024


def _pairs(items):
    value = {}
    for key, part in items:
        if key in value:
            raise ValueError()
        value[key] = part
    return value


def _fields(value, names):
    if type(value) is not dict or set(value) != set(names.split()):
        raise ValueError()


def _scalars(value, depth=0):
    if type(value) is str:
        value.encode("utf-8")
    elif type(value) in (dict, list):
        if depth >= 8:
            raise ValueError()
        if type(value) is dict:
            for key, part in value.items():
                key.encode("utf-8")
                _scalars(part, depth + 1)
        else:
            for part in value:
                _scalars(part, depth + 1)


def _counter(value, positive=False):
    if (
        type(value) is not str
        or re.fullmatch(r"0|[1-9][0-9]{0,18}", value) is None
        or not int(positive) <= int(value) <= 2**63 - 1
    ):
        raise ValueError()


def _name(value):
    if normalize_name(value) != value:
        raise ValueError()


def _date(value):
    if value is None:
        return
    if (
        type(value) is not str
        or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z", value
        )
        is None
    ):
        raise ValueError()
    datetime.fromisoformat(value)


def _entry(value, kind):
    _fields(
        value,
        "id name revision position active"
        if kind == "categories"
        else "id name category revision position state message captured deleted deleted_category replacement",
    )
    _identity(value["id"])
    _name(value["name"])
    _counter(value["revision"], True)
    _counter(value["position"], kind == "boards")
    if kind == "categories":
        if type(value["active"]) is not bool:
            raise ValueError()
        return
    _identity(value["category"])
    if value["state"] not in (
        "active",
        "deleted",
        "original",
        "original-deleted",
        "original-purged",
    ):
        raise ValueError()
    original = value["state"].startswith("original")
    _date(value["captured"])
    _date(value["deleted"])
    if value["deleted_category"] is not None:
        _name(value["deleted_category"])
    if value["replacement"] is not None:
        _identity(value["replacement"])
    if original:
        if (
            any(value[key] is not None for key in ("captured", "deleted", "deleted_category"))
            or value["replacement"] == value["id"]
        ):
            raise ValueError()
    elif (
        value["captured"] is None
        or value["replacement"] is not None
        or (
            value["state"] == "deleted"
            and (value["deleted"] is None or value["deleted_category"] is None)
        )
        or (
            value["state"] == "active"
            and (value["deleted"] is not None or value["deleted_category"] is not None)
        )
    ):
        raise ValueError()
    LogicalMessage.from_json(json.dumps(value["message"]))


def validate_response(data, request, kind, catalog, expected=None, after=None):
    if type(data) is not bytes or not 1 <= len(data) <= MAX_BYTES:
        return False
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs)
        _scalars(value)
        _fields(value, "version request kind stamp catalog entries next")
        _identity(request)
        if (
            type(value["version"]) is not int
            or value["version"] != 1
            or value["request"] != request
            or kind not in ("categories", "boards")
            or value["kind"] != kind
        ):
            return False
        stamp = decode(json.dumps(value["stamp"]).encode())
        if stamp is None or (expected is not None and stamp != expected):
            return False
        _fields(value["catalog"], "id revision sha256")
        binding = value["catalog"]
        if (
            binding != catalog
            or type(binding["id"]) is not str
            or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", binding["id"]) is None
            or type(binding["sha256"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", binding["sha256"]) is None
        ):
            return False
        _counter(binding["revision"], True)
        if type(value["entries"]) is not list or len(value["entries"]) > 32:
            return False
        previous = after or ""
        if after is not None:
            _identity(after)
        for entry in value["entries"]:
            _entry(entry, kind)
            if entry["id"] <= previous:
                return False
            previous = entry["id"]
        if value["next"] is not None:
            _identity(value["next"])
            if not value["entries"] or value["next"] != previous:
                return False
        return True
    except ValueError, TypeError, KeyError, UnicodeError, RecursionError:
        return False
