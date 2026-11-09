"""Immutable Rotation-only sources; never ordinary Library rows or HA targets."""

import json
from uuid import UUID

from .message import LogicalMessage

BLANK_SOURCE_ID = UUID("0fd4e1d3-afa4-5788-9408-0e1ca5c24eb2")
BLANK_SOURCE_NAME = "blank"
BLANK_SOURCE_MESSAGE = LogicalMessage.blank()


def is_blank_source(identity):
    return identity == BLANK_SOURCE_ID or identity == str(BLANK_SOURCE_ID)


def blank_source():
    """A detached public immutable source for the scoped Rotation reader only."""
    return dict(
        id=str(BLANK_SOURCE_ID),
        name=BLANK_SOURCE_NAME,
        message=json.loads(BLANK_SOURCE_MESSAGE.to_json()),
        immutable=True,
    )
