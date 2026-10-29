"""Private board bindings and credential receipts; never Library/export data."""

import hashlib
import json
import re
from dataclasses import dataclass

from .shared_settings import SharedSettingsError, _exact, _pairs, actor, identity

MAX_BYTES = 1024 * 1024
KINDS = frozenset({"local_api_key", "enablement_token"})


def revision(value, *, zero=False):
    if type(value) is not str or re.fullmatch(r"0|[1-9][0-9]{0,18}", value) is None:
        raise SharedSettingsError("invalid_board_provisioning")
    result = int(value)
    if not (0 if zero else 1) <= result <= 2**63 - 1:
        raise SharedSettingsError("invalid_board_provisioning")
    return result


def secret(value):
    if value is not None and (
        type(value) is not str
        or not 1 <= len(value) <= 512
        or any(not 33 <= ord(character) <= 126 for character in value)
    ):
        raise SharedSettingsError("invalid_board_provisioning")


def proposal(board, kind, rev, value):
    identity(board)
    if type(kind) is not str or kind not in KINDS:
        raise SharedSettingsError("invalid_board_provisioning")
    revision(rev)
    secret(value)
    return dict(board=board, kind=kind, revision=rev, value=value)


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _fingerprint(context, operation, owner, change):
    return hashlib.sha256(_encode([*context, operation, owner, change])).hexdigest()


def _validate(value):
    _exact(value, "version coordinator history collection revision bindings entries receipts")
    if type(value["version"]) is not int or value["version"] != 1:
        raise SharedSettingsError("invalid_board_provisioning")
    context = actor(value["coordinator"]), actor(value["history"]), identity(value["collection"])
    counter = revision(value["revision"], zero=True)
    if type(value["bindings"]) is not list or len(value["bindings"]) > 256:
        raise SharedSettingsError("invalid_board_provisioning")
    bindings, native, previous = {}, set(), ""
    for row in value["bindings"]:
        _exact(row, "board native")
        key, target = identity(row["board"]), actor(row["native"])
        if key <= previous or target in native:
            raise SharedSettingsError("invalid_board_provisioning")
        bindings[key], previous = target, key
        native.add(target)
    if (
        type(value["receipts"]) is not list
        or len(value["receipts"]) > 256
        or counter < len(value["receipts"])
    ):
        raise SharedSettingsError("invalid_board_provisioning")
    latest, operations = {}, set()
    for row in value["receipts"]:
        _exact(row, "operation actor board kind revision removed fingerprint")
        operation = identity(row["operation"])
        actor(row["actor"])
        change = proposal(row["board"], row["kind"], row["revision"], None)
        key = change["board"], change["kind"]
        if (
            operation in operations
            or key[0] not in bindings
            or type(row["removed"]) is not bool
            or type(row["fingerprint"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", row["fingerprint"]) is None
            or key in latest
            and revision(row["revision"]) <= revision(latest[key]["revision"])
        ):
            raise SharedSettingsError("invalid_board_provisioning")
        operations.add(operation)
        latest[key] = row
    if type(value["entries"]) is not list or len(value["entries"]) != len(latest):
        raise SharedSettingsError("invalid_board_provisioning")
    seen, previous = set(), ("", "")
    for row in value["entries"]:
        _exact(row, "board kind revision value")
        proposal(
            **dict(board=row["board"], kind=row["kind"], rev=row["revision"], value=row["value"])
        )
        key = row["board"], row["kind"]
        receipt = latest.get(key)
        if (
            key <= previous
            or receipt is None
            or row["revision"] != receipt["revision"]
            or (row["value"] is None) != receipt["removed"]
            or _fingerprint(context, receipt["operation"], receipt["actor"], row)
            != receipt["fingerprint"]
        ):
            raise SharedSettingsError("invalid_board_provisioning")
        seen.add(key)
        previous = key
    if seen != latest.keys():
        raise SharedSettingsError("invalid_board_provisioning")


@dataclass(frozen=True, slots=True, repr=False, init=False)
class BoardProvisioning:
    """Immutable sensitive bytes; only a platform storage owner may serialize them."""

    _bytes: bytes

    def __init__(self, raw):
        if type(raw) is not bytes or not 1 <= len(raw) <= MAX_BYTES:
            raise SharedSettingsError("invalid_board_provisioning")
        try:
            value = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
            _validate(value)
            encoded = _encode(value)
            if len(encoded) > MAX_BYTES:
                raise SharedSettingsError("invalid_board_provisioning")
        except ValueError, TypeError, UnicodeError, RecursionError:
            raise SharedSettingsError("invalid_board_provisioning") from None
        object.__setattr__(self, "_bytes", encoded)

    @classmethod
    def empty(cls, context):
        return cls(
            _encode(
                dict(
                    version=1,
                    coordinator=context[0],
                    history=context[1],
                    collection=context[2],
                    revision="0",
                    bindings=[],
                    entries=[],
                    receipts=[],
                )
            )
        )

    def private_bytes(self):
        return self._bytes

    def document(self):
        return json.loads(self._bytes)

    @property
    def context(self):
        value = self.document()
        return tuple(value[key] for key in ("coordinator", "history", "collection"))

    @property
    def bindings(self):
        return {row["board"]: row["native"] for row in self.document()["bindings"]}

    def bind(self, board, native, available):
        identity(board)
        actor(native)
        bindings = self.bindings
        if board in bindings:
            if bindings[board] != native:
                raise SharedSettingsError("board_binding_changed")
            return self
        if native not in available or native in bindings.values():
            raise SharedSettingsError("unknown_shared_board")
        value = self.document()
        value["bindings"].append(dict(board=board, native=native))
        value["bindings"].sort(key=lambda row: row["board"])
        value["revision"] = str(revision(value["revision"], zero=True) + 1)
        return BoardProvisioning(_encode(value))

    def lookup(self, operation, owner):
        identity(operation)
        actor(owner)
        for row in self.document()["receipts"]:
            if row["operation"] == operation:
                if row["actor"] != owner:
                    raise SharedSettingsError("credential_operation_mismatch")
                return {key: row[key] for key in ("board", "kind", "revision", "removed")}
        return None

    def receive(self, operation, owner, board, kind, rev, value):
        identity(operation)
        actor(owner)
        change = proposal(board, kind, rev, value)
        document = self.document()
        fingerprint = _fingerprint(self.context, operation, owner, change)
        for row in document["receipts"]:
            if row["operation"] == operation:
                if row["actor"] != owner or row["fingerprint"] != fingerprint:
                    raise SharedSettingsError("credential_operation_mismatch")
                return self, self.lookup(operation, owner)
        if board not in self.bindings or len(document["receipts"]) >= 256:
            raise SharedSettingsError("credential_provisioning_unavailable")
        old = next(
            (row for row in document["entries"] if (row["board"], row["kind"]) == (board, kind)),
            None,
        )
        if old is not None and revision(rev) <= revision(old["revision"]):
            raise SharedSettingsError("stale_credential_revision")
        document["entries"] = [
            row for row in document["entries"] if (row["board"], row["kind"]) != (board, kind)
        ]
        document["entries"].append(change)
        document["entries"].sort(key=lambda row: (row["board"], row["kind"]))
        document["receipts"].append(
            dict(
                operation=operation,
                actor=owner,
                board=board,
                kind=kind,
                revision=rev,
                removed=value is None,
                fingerprint=fingerprint,
            )
        )
        document["revision"] = str(revision(document["revision"], zero=True) + 1)
        result = BoardProvisioning(_encode(document))
        return result, result.lookup(operation, owner)

    def resolve(self, native, kind):
        """Trusted native provider projection only, never a gateway read command."""
        actor(native)
        if kind not in KINDS:
            raise SharedSettingsError("invalid_board_provisioning")
        board = next((key for key, target in self.bindings.items() if target == native), None)
        return next(
            (
                row["value"]
                for row in self.document()["entries"]
                if (row["board"], row["kind"]) == (board, kind)
            ),
            None,
        )

    def recovery_metadata(self):
        value = self.document()
        return _encode(
            {key: value[key] for key in ("version", "coordinator", "history", "collection")}
            | {
                "receipts": [
                    {
                        key: row[key]
                        for key in ("operation", "actor", "board", "kind", "revision", "removed")
                    }
                    for row in value["receipts"]
                ]
            }
        )
