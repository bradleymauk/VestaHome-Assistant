"""Bounded candidate codecs only; no registered write dispatcher or new authority."""

import json
from dataclasses import dataclass

from .domain.library import LibraryError, _identity
from .domain.library_names import normalize_name
from .gateway_library_mutations import LibraryMutationRequest
from .gateway_library_response import _counter, _fields, _scalars
from .gateway_pairing_json import _constant, _pairs
from .gateway_snapshot_stamp import decode
from .library_receipts import OperationResult, OperationToken

MAX_BYTES = 4096
FAILURES = frozenset({"conflict", "denied", "expired", "invalid", "unavailable"})


@dataclass(frozen=True, slots=True, repr=False)
class MutationEnvelope:
    request: str
    phase: str
    proposal: LibraryMutationRequest
    token: OperationToken | None


def _document(data):
    if type(data) is not bytes or not 1 <= len(data) <= MAX_BYTES:
        raise ValueError()
    value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    _scalars(value)
    return value


def _token(value, collection):
    _fields(value, "collection sequence nonce")
    _identity(value["collection"])
    _identity(value["nonce"])
    _counter(value["sequence"], positive=True)
    if value["collection"] != collection:
        raise ValueError()
    return OperationToken(value["collection"], int(value["sequence"]), value["nonce"])


def read_request(data):
    """Validate exact original bytes; metadata does not establish write authority."""
    try:
        value = _document(data)
        _fields(value, "version kind request phase proposal token")
        if type(value["version"]) is not int or value["version"] != 1:
            raise ValueError()
        if value["kind"] != "library-mutation" or value["phase"] not in (
            "prepare",
            "execute",
            "reconcile",
        ):
            raise ValueError()
        _identity(value["request"])
        proposal = value["proposal"]
        _fields(proposal, "stamp command identity revision name category")
        stamp = decode(json.dumps(proposal["stamp"]).encode("utf-8"))
        _counter(proposal["revision"], positive=True)
        request = LibraryMutationRequest(
            stamp,
            proposal["command"],
            proposal["identity"],
            int(proposal["revision"]),
            proposal["name"],
            proposal["category"],
        )
        if request.name is not None and normalize_name(request.name) != request.name:
            raise ValueError()
        token = None if value["token"] is None else _token(value["token"], stamp.collection)
        if (value["phase"] == "prepare") != (token is None):
            raise ValueError()
        return MutationEnvelope(value["request"], value["phase"], request, token)
    except ValueError, TypeError, UnicodeError, RecursionError, LibraryError:
        return None


def read_response(data, expected):
    """Return typed outcome only after exact phase/request/token/result correlation."""
    try:
        if type(expected) is not MutationEnvelope:
            raise ValueError()
        value = _document(data)
        _fields(value, "version kind request phase status token result code")
        if (
            type(value["version"]) is not int
            or value["version"] != 1
            or value["kind"] != "library-mutation-result"
            or value["request"] != expected.request
            or value["phase"] != expected.phase
        ):
            raise ValueError()
        if value["status"] == "failed":
            if (
                value["token"] is not None
                or value["result"] is not None
                or value["code"] not in FAILURES
            ):
                raise ValueError()
            return value
        if value["code"] is not None:
            raise ValueError()
        token = _token(value["token"], expected.proposal.stamp.collection)
        if expected.token is not None and token != expected.token:
            raise ValueError()
        status = value["status"]
        if status == "prepared":
            if expected.phase != "prepare" or value["result"] is not None:
                raise ValueError()
        elif status == "pending":
            if expected.phase != "reconcile" or value["result"] is not None:
                raise ValueError()
        elif status == "committed":
            if expected.phase == "prepare":
                raise ValueError()
            result = value["result"]
            _fields(result, "generation identity revision")
            _counter(result["generation"])
            _counter(result["revision"], positive=True)
            delta = int(result["revision"]) - expected.proposal.revision
            if (
                result["identity"] != expected.proposal.identity
                or delta not in (0, 1)
                or int(result["generation"]) != expected.proposal.stamp.generation + delta
            ):
                raise ValueError()
        else:
            raise ValueError()
        return value
    except ValueError, TypeError, UnicodeError, RecursionError, LibraryError:
        return None


def encode_response(expected, outcome=None, *, failure=None):
    """Encode metadata from trusted host outcome; never serialize exception text."""
    token = outcome if type(outcome) is OperationToken else expected.token
    result = None
    if failure is not None:
        status, token = "failed", None
    elif expected.phase == "prepare" and type(outcome) is OperationToken:
        status = "prepared"
    elif expected.phase == "reconcile" and outcome is None:
        status = "pending"
    elif (
        type(outcome) is OperationResult
        and len(outcome.references) == 1
        and outcome.affected is None
    ):
        status = "committed"
        identity, revision = outcome.references[0]
        result = {
            "generation": str(outcome.generation),
            "identity": identity,
            "revision": str(revision),
        }
    else:
        raise LibraryError("invalid_library_mutation")
    value = {
        "version": 1,
        "kind": "library-mutation-result",
        "request": expected.request,
        "phase": expected.phase,
        "status": status,
        "token": None
        if token is None
        else {
            "collection": token.collection_id,
            "sequence": str(token.sequence),
            "nonce": token.nonce,
        },
        "result": result,
        "code": failure,
    }
    data = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    if read_response(data, expected) is None:
        raise LibraryError("invalid_library_mutation")
    return data
