"""Payload-free in-memory operation outcomes, not wire or delivery receipts."""

from enum import StrEnum


class PublishStatus(StrEnum):
    IDLE = "idle"
    SENDING = "sending"
    ACKNOWLEDGED = "acknowledged"
    UNCERTAIN = "delivery_uncertain"
    FAILED = "failed"
    CANCELLED = "cancelled_before_dispatch"


class ReadbackStatus(StrEnum):
    IDLE = "idle"
    PENDING = "pending"
    MATCHED = "matched"
    DIFFERENT = "different"
    FAILED = "failed"
    SUPERSEDED = "superseded"
