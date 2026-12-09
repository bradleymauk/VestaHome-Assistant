"""Immutable Rotation-only sources; never ordinary Library rows or HA targets."""

from typing import TypedDict
from uuid import UUID

from .message import LogicalMessage, MessageData, NoteMessage

BLANK_SOURCE_ID = UUID("0fd4e1d3-afa4-5788-9408-0e1ca5c24eb2")
CAPTURED_BOARD_SOURCE_ID = UUID("33b96112-789e-4ee9-9fea-cc6c1072cd16")
CAPTURED_NOTE_SOURCE_ID = CAPTURED_BOARD_SOURCE_ID
BLANK_SOURCE_NAME = "blank"
BLANK_SOURCE_MESSAGE = LogicalMessage.blank()


class BlankSourceData(TypedDict):
    id: str
    name: str
    message: MessageData
    immutable: bool


def is_blank_source(identity: object) -> bool:
    return identity == BLANK_SOURCE_ID or identity == str(BLANK_SOURCE_ID)


def blank_source(product: str = "Flagship") -> BlankSourceData:
    """A detached public immutable source for the scoped Rotation reader only."""
    return {
        "id": str(BLANK_SOURCE_ID),
        "name": BLANK_SOURCE_NAME,
        "message": (NoteMessage.blank() if product == "Note" else BLANK_SOURCE_MESSAGE).to_data(),
        "immutable": True,
    }
