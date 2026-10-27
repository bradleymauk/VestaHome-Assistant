"""Strict candidate adoption codecs; parsing alone grants no write authority."""

import json
import re
from dataclasses import dataclass

from .domain.library import _identity
from .domain.library_names import comparison_key, normalize_name
from .domain.message import LogicalMessage
from .gateway_library_response import _counter, _date, _fields, _scalars
from .gateway_pairing_json import _constant, _pairs
from .gateway_snapshot_stamp import decode

MAX_BYTES = 262144
MAX_CATEGORIES = 16
MAX_BOARDS = 32


@dataclass(frozen=True, slots=True, repr=False)
class AdoptionEnvelope:
    """Owned checked bytes, never a retained live review or an execution permit."""

    _bytes: bytes

    def encode(self):
        """Re-encode the exact admitted original without changing its identity."""
        return self._bytes


def _document(data):
    if type(data) is not bytes or not 1 <= len(data) <= MAX_BYTES:
        raise ValueError()
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    _scalars(value)
    return value


def _version(value):
    if type(value["version"]) is not int or value["version"] != 1:
        raise ValueError()


def _catalog(value):
    _fields(value, "id revision sha256")
    if (
        type(value["id"]) is not str
        or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value["id"]) is None
        or type(value["sha256"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) is None
    ):
        raise ValueError()
    _counter(value["revision"], True)


def _array(value, field, maximum):
    result = value[field]
    if type(result) is not list or len(result) > maximum:
        raise ValueError()
    return result


def _token(value, collection):
    _fields(value, "collection sequence nonce")
    _identity(value["collection"])
    _identity(value["nonce"])
    _counter(value["sequence"], True)
    if value["collection"] != collection:
        raise ValueError()


def _creation(value, identities, names, previous):
    _counter(value["source"])
    source = int(value["source"])
    _identity(value["id"])
    name = value["name"]
    if normalize_name(name) != name:
        raise ValueError()
    key = comparison_key(name)
    if not previous < source <= 2**31 - 1 or value["id"] in identities or key in names:
        raise ValueError()
    identities.add(value["id"])
    names.add(key)
    return source


def _required_date(value):
    if value is None:
        raise ValueError()
    _date(value)


def _creations(proposal):
    categories = _array(proposal, "categories", MAX_CATEGORIES)
    boards = _array(proposal, "boards", MAX_BOARDS)
    if not categories and not boards:
        raise ValueError()
    identities, names, category_ids = set(), set(), set()
    previous = -1
    for category in categories:
        _fields(category, "source id name")
        previous = _creation(category, identities, names, previous)
        if comparison_key(category["name"]) == "SAVED":
            raise ValueError()
        category_ids.add(category["id"])
    names, previous, targets = set(), -1, {}
    for board in boards:
        _fields(board, "source id name category category_revision captured message")
        previous = _creation(board, identities, names, previous)
        _identity(board["category"])
        category, revision = board["category"], board["category_revision"]
        if category in category_ids:
            if revision is not None:
                raise ValueError()
        else:
            _counter(revision, True)
            if category in targets and targets[category] != revision:
                raise ValueError()
            targets[category] = revision
        _required_date(board["captured"])
        LogicalMessage.from_json(json.dumps(board["message"]))
    if identities.intersection(targets):
        raise ValueError()


def _request(value):
    _fields(value, "version kind request phase proposal token")
    _version(value)
    _identity(value["request"])
    if value["kind"] != "library-adoption" or value["phase"] not in (
        "prepare",
        "execute",
        "reconcile",
    ):
        raise ValueError()
    proposal = value["proposal"]
    _fields(proposal, "stamp catalog command categories boards")
    if proposal["command"] != "adopt_saved_copies":
        raise ValueError()
    stamp = decode(json.dumps(proposal["stamp"]).encode())
    if stamp is None:
        raise ValueError()
    _catalog(proposal["catalog"])
    _creations(proposal)
    if value["phase"] == "prepare":
        if value["token"] is not None:
            raise ValueError()
    else:
        _token(value["token"], stamp.collection)


def read_request(data):
    """Admit candidate syntax only; fail without exposing private parser details."""
    try:
        _request(_document(data))
        return AdoptionEnvelope(data)
    except ValueError, TypeError, UnicodeError, RecursionError, KeyError:
        return None


def _created(result, proposal, field, maximum):
    created = _array(result, field, maximum)
    if len(created) != len(proposal[field]):
        raise ValueError()
    for actual, expected in zip(created, proposal[field], strict=True):
        _fields(actual, "id revision")
        _identity(actual["id"])
        if actual["id"] != expected["id"] or actual["revision"] != "1":
            raise ValueError()


def _receipt(result, proposal):
    _fields(result, "generation committed categories boards")
    _counter(result["generation"], True)
    generation = int(proposal["stamp"]["generation"])
    if generation == 2**63 - 1 or int(result["generation"]) != generation + 1:
        raise ValueError()
    _required_date(result["committed"])
    _created(result, proposal, "categories", MAX_CATEGORIES)
    _created(result, proposal, "boards", MAX_BOARDS)


def _response(value, original):
    _fields(value, "version kind request phase status token result code")
    _version(value)
    phase, status = original["phase"], value["status"]
    if (
        value["kind"] != "library-adoption-result"
        or value["request"] != original["request"]
        or value["phase"] != phase
    ):
        raise ValueError()
    if status == "failed":
        if (
            value["token"] is not None
            or value["result"] is not None
            or value["code"] not in ("conflict", "denied", "expired", "invalid", "unavailable")
        ):
            raise ValueError()
        return
    if value["code"] is not None:
        raise ValueError()
    proposal = original["proposal"]
    _token(value["token"], proposal["stamp"]["collection"])
    if phase != "prepare" and value["token"] != original["token"]:
        raise ValueError()
    if (status == "prepared" and phase == "prepare") or (
        status == "pending" and phase == "reconcile"
    ):
        if value["result"] is not None:
            raise ValueError()
        return
    if status != "committed" or phase == "prepare":
        raise ValueError()
    _receipt(value["result"], proposal)


def read_response(data, original):
    """Check exact original correlation and the complete receipt, without persisting it."""
    if type(original) is not AdoptionEnvelope:
        return None
    try:
        request = _document(original.encode())
        _request(request)
        _response(_document(data), request)
        return AdoptionEnvelope(data)
    except ValueError, TypeError, UnicodeError, RecursionError, KeyError:
        return None


def encode_response(original, outcome, *, failure=None):
    """Project only checked original metadata; never expose storage/parser details."""
    value = _document(original.encode())
    _request(value)
    phase = value["phase"]
    token, result = value["token"], None
    status = "failed" if failure else "pending"
    if failure:
        token = None
    elif phase == "prepare":
        status = "prepared"
        token = {
            "collection": outcome.collection_id,
            "sequence": str(outcome.sequence),
            "nonce": outcome.nonce,
        }
    elif outcome is not None:
        status, result = "committed", _document(outcome.payload)
    response = {
        "version": 1,
        "kind": "library-adoption-result",
        "request": value["request"],
        "phase": phase,
        "status": status,
        "token": token,
        "result": result,
        "code": failure,
    }
    payload = json.dumps(response, separators=(",", ":")).encode()
    if read_response(payload, original) is None:
        raise ValueError()
    return payload
