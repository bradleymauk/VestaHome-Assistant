"""Private independently supplied checkpoint metadata, never a network grant."""

import json
from dataclasses import dataclass

from .gateway_approvals import MAX_REVISION, ApprovalError, ApprovalState
from .gateway_identity import CoordinatorIdentity, ExpectedCheckpoint
from .gateway_pairing_json import _constant, _pairs

MAX_CHECKPOINT_BYTES = 8192


@dataclass(frozen=True, repr=False)
class CheckpointRecord:
    """One explicit installation's management expectation; no credentials."""

    origin: str
    coordinator: str
    revision: int = 0
    checkpoint: ExpectedCheckpoint | None = None

    def __post_init__(self):
        ApprovalState(self.origin, self.coordinator)
        if type(self.revision) is not int or not 0 <= self.revision <= MAX_REVISION:
            raise ApprovalError()
        if self.checkpoint is None:
            if self.revision != 0:
                raise ApprovalError()
        elif (
            type(self.checkpoint) is not ExpectedCheckpoint
            or self.revision == 0
            or (self.checkpoint.identity.origin, self.checkpoint.identity.coordinator)
            != (self.origin, self.coordinator)
        ):
            raise ApprovalError()

    def advance(self, checkpoint):
        """Exact same-history successor only; never bless a rollback or new history."""
        proposed = CheckpointRecord(self.origin, self.coordinator, self.revision + 1, checkpoint)
        previous = self.checkpoint
        if previous is None:
            if checkpoint.identity.revision != 1 or checkpoint.ledger_generation != 0:
                raise ApprovalError()
        elif (
            checkpoint.identity != previous.identity
            or checkpoint.ledger_generation != previous.ledger_generation + 1
        ):
            raise ApprovalError()
        return proposed

    def encode(self):
        checkpoint = self.checkpoint
        return json.dumps(
            {
                "version": 1,
                "origin": self.origin,
                "coordinator": self.coordinator,
                "revision": self.revision,
                "checkpoint": None
                if checkpoint is None
                else {
                    "identity": json.loads(checkpoint.identity.encode()),
                    "generation": checkpoint.ledger_generation,
                    "digest": checkpoint.ledger_digest,
                },
            },
            ensure_ascii=True,
            separators=(",", ":"),
        )

    @classmethod
    def decode(cls, payload):
        try:
            if type(payload) is not str or len(payload.encode("utf-8")) > MAX_CHECKPOINT_BYTES:
                raise ApprovalError()
            value = json.loads(payload, object_pairs_hook=_pairs, parse_constant=_constant)
            if (
                type(value) is not dict
                or set(value) != {"version", "origin", "coordinator", "revision", "checkpoint"}
                or type(value["version"]) is not int
                or value["version"] != 1
            ):
                raise ApprovalError()
            checkpoint = value["checkpoint"]
            if checkpoint is not None:
                if type(checkpoint) is not dict or set(checkpoint) != {
                    "identity",
                    "generation",
                    "digest",
                }:
                    raise ApprovalError()
                checkpoint = ExpectedCheckpoint(
                    CoordinatorIdentity.decode(json.dumps(checkpoint["identity"])),
                    checkpoint["generation"],
                    checkpoint["digest"],
                )
            return cls(value["origin"], value["coordinator"], value["revision"], checkpoint)
        except ValueError, TypeError, KeyError, RecursionError:
            raise ApprovalError() from None
