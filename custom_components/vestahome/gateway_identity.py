"""Private integration-owned identity and independently expected checkpoints.

Not a discovery ID, authenticated Describe response or whole-host rollback proof.
"""

import hashlib
import json
import re
from dataclasses import dataclass

from .gateway_approvals import MAX_REVISION, ApprovalError, protected_root
from .gateway_authorization import GatewayAuthorizationError, _identity
from .gateway_ledger import LedgerState
from .gateway_pairing_json import _constant, _pairs

MAX_IDENTITY_BYTES = 4096


@dataclass(frozen=True, repr=False)
class CoordinatorIdentity:
    """Durable server metadata; only explicit initialization creates IDs."""

    origin: str
    coordinator: str
    history: str
    revision: int = 1

    def __post_init__(self):
        try:
            protected_root(self.origin)
            _identity(self.coordinator)
            _identity(self.history)
            if (
                self.coordinator == self.history
                or type(self.revision) is not int
                or not 1 <= self.revision <= MAX_REVISION
            ):
                raise ApprovalError()
        except GatewayAuthorizationError:
            raise ApprovalError() from None

    def encode(self):
        return json.dumps(
            {
                "version": 1,
                "origin": self.origin,
                "coordinator": self.coordinator,
                "history": self.history,
                "revision": self.revision,
            },
            ensure_ascii=True,
            separators=(",", ":"),
        )

    @classmethod
    def decode(cls, payload):
        try:
            if type(payload) is not str or len(payload.encode("utf-8")) > MAX_IDENTITY_BYTES:
                raise ApprovalError()
            value = json.loads(payload, object_pairs_hook=_pairs, parse_constant=_constant)
            if (
                type(value) is not dict
                or set(value) != {"version", "origin", "coordinator", "history", "revision"}
                or type(value["version"]) is not int
                or value["version"] != 1
            ):
                raise ApprovalError()
            return cls(value["origin"], value["coordinator"], value["history"], value["revision"])
        except ValueError, TypeError, KeyError, RecursionError:
            raise ApprovalError() from None


@dataclass(frozen=True, repr=False)
class ExpectedCheckpoint:
    """Trusted independent owner input, never read from the same restored backup.

    Exact equality detects stale or same-generation replaced snapshots relative
    to this expectation. The SHA-256 digest is not an authenticity signature.
    """

    identity: CoordinatorIdentity
    ledger_generation: int
    ledger_digest: str

    def __post_init__(self):
        if (
            type(self.identity) is not CoordinatorIdentity
            or type(self.ledger_generation) is not int
            or not 0 <= self.ledger_generation <= MAX_REVISION
            or type(self.ledger_digest) is not str
            or re.fullmatch(r"[0-9a-f]{64}", self.ledger_digest) is None
        ):
            raise ApprovalError()

    @classmethod
    def capture(cls, identity, ledger):
        """Explicit trusted review seam; capturing a restored store is not validation."""
        if (
            type(identity) is not CoordinatorIdentity
            or type(ledger) is not LedgerState
            or (identity.origin, identity.coordinator, identity.history)
            != (ledger.origin, ledger.coordinator, ledger.history)
        ):
            raise ApprovalError()
        return cls(
            identity, ledger.revision, hashlib.sha256(ledger.encode().encode("utf-8")).hexdigest()
        )

    def matches(self, identity, ledger):
        return self == self.capture(identity, ledger)
