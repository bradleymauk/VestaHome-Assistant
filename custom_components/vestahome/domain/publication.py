"""Payload-free in-memory operation outcomes, not wire or delivery receipts."""

from enum import StrEnum


class PublishStatus(StrEnum):
    IDLE = "idle"
    SENDING = "sending"
    ACKNOWLEDGED = "acknowledged"
    UNCERTAIN = "delivery_uncertain"
    FAILED = "failed"
    CANCELLED = "cancelled_before_dispatch"


class PublicationOutcome(StrEnum):
    """Caller-facing interpretation of acknowledgement or retained evidence."""

    PUBLISHED = "published"
    STARTED = "started"
    BLOCKED = "blocked"
    UNCERTAIN = "uncertain"
    FAILED = "failed"

    @classmethod
    def from_receipt(cls, receipt, *, rotation=False, verified=None):
        state = receipt.get("state") if type(receipt) is dict else None
        status = {
            "published": cls.PUBLISHED,
            "running": cls.STARTED,
            "blocked": cls.BLOCKED,
            "expired": cls.BLOCKED,
        }.get(state, cls.UNCERTAIN)
        if rotation and state in {"active", "completed", "replaced", "interrupted", "blocked"}:
            acknowledged = receipt.get("acknowledged_slots")
            if type(acknowledged) is int and acknowledged > 0:
                return cls.STARTED
        if status == cls.UNCERTAIN and verified == "publish_failed":
            return cls.FAILED
        return status

    @property
    def board_status(self):
        if self == self.PUBLISHED:
            return PublishStatus.ACKNOWLEDGED
        return PublishStatus.FAILED if self == self.FAILED else PublishStatus.UNCERTAIN


class ReadbackStatus(StrEnum):
    IDLE = "idle"
    PENDING = "pending"
    MATCHED = "matched"
    DIFFERENT = "different"
    FAILED = "failed"
    SUPERSEDED = "superseded"
