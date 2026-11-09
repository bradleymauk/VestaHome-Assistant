"""Private guarded-checkpoint format; not a migration of checkpoint version one."""

import json
from dataclasses import dataclass, replace

from .gateway_approvals import ApprovalError
from .gateway_authorization import _identity
from .gateway_checkpoint import MAX_CHECKPOINT_BYTES, CheckpointRecord
from .gateway_identity import CoordinatorIdentity, ExpectedCheckpoint
from .gateway_pairing_json import _constant, _pairs


def _encode(checkpoint):
    if checkpoint is None:
        return None
    return {
        "identity": json.loads(checkpoint.identity.encode()),
        "generation": checkpoint.ledger_generation,
        "digest": checkpoint.ledger_digest,
    }


def _decode(value):
    if value is None:
        return None
    if type(value) is not dict or set(value) != {"identity", "generation", "digest"}:
        raise ApprovalError()
    return ExpectedCheckpoint(
        CoordinatorIdentity.decode(json.dumps(value["identity"])),
        value["generation"],
        value["digest"],
    )


@dataclass(frozen=True, repr=False)
class CommitCheckpoint:
    """A confirmed hash and at most one exact, durably prepared successor hash.

    The successor includes the ledger's original principal/review/result receipt
    in its digest. Pending state is never an admission expectation. Only the
    successor hash can settle it: the old hash cannot prove an absent commit
    rather than a restored ledger. Recovery cannot reconstruct an approval.
    """

    origin: str
    coordinator: str
    revision: int = 0
    checkpoint: ExpectedCheckpoint | None = None
    pending: ExpectedCheckpoint | None = None
    enrollment: dict | None = None

    def __post_init__(self):
        CheckpointRecord(self.origin, self.coordinator, self.revision, self.checkpoint)
        if self.pending is not None and (
            type(self.pending) is not ExpectedCheckpoint
            or self.checkpoint is None
            or self.pending.identity != self.checkpoint.identity
            or self.pending.ledger_generation != self.checkpoint.ledger_generation + 1
        ):
            raise ApprovalError()
        if self.enrollment is not None:
            if (
                self.checkpoint is None
                or type(self.enrollment) is not dict
                or set(self.enrollment) - {"kind"} != {"operation", "details"}
                or type(self.enrollment["details"]) is not dict
                or set(self.enrollment["details"]) - {"label", "customization", "app_version"}
                or "kind" in self.enrollment
                and (self.enrollment["kind"] != "unpair" or self.enrollment["details"])
            ):
                raise ApprovalError()
            _identity(self.enrollment["operation"])

    def seed(self, checkpoint):
        """Explicit trusted first use, only the original empty ledger generation."""
        if self.revision != 0:
            raise ApprovalError()
        record = CheckpointRecord(self.origin, self.coordinator).advance(checkpoint)
        return replace(self, revision=record.revision, checkpoint=record.checkpoint)

    def prepare(self, before, after, enrollment=None):
        if (
            self.checkpoint is None
            or self.pending is not None
            or self.enrollment is not None
            or before != self.checkpoint
            or type(after) is not ExpectedCheckpoint
        ):
            raise ApprovalError()
        return replace(self, revision=self.revision + 1, pending=after, enrollment=enrollment)

    def settle(self, observed):
        if self.pending is None or observed != self.pending:
            raise ApprovalError()
        return replace(self, revision=self.revision + 1, checkpoint=observed, pending=None)

    def finish_enrollment(self):
        """Clear the completed computer-policy participant."""
        if self.pending is not None or self.enrollment is None:
            raise ApprovalError()
        return replace(self, revision=self.revision + 1, enrollment=None)

    def encode(self):
        return json.dumps(
            {
                "version": 1,
                "origin": self.origin,
                "coordinator": self.coordinator,
                "revision": self.revision,
                "checkpoint": _encode(self.checkpoint),
                "pending": _encode(self.pending),
                **({"enrollment": self.enrollment} if self.enrollment is not None else {}),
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
                or set(value) - {"enrollment"}
                != {"version", "origin", "coordinator", "revision", "checkpoint", "pending"}
                or type(value["version"]) is not int
                or value["version"] != 1
            ):
                raise ApprovalError()
            return cls(
                value["origin"],
                value["coordinator"],
                value["revision"],
                _decode(value["checkpoint"]),
                _decode(value["pending"]),
                value.get("enrollment"),
            )
        except ValueError, TypeError, KeyError, RecursionError:
            raise ApprovalError() from None
