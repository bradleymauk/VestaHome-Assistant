"""Typed scheduled content; a rotation never decodes as one logical board."""

import json
from typing import Literal, TypedDict, cast

from . import rotation_json
from .message import LogicalMessage, MessageData, NoteMessage
from .rotations import BoardRotation

type PublicationContent = LogicalMessage | NoteMessage | BoardRotation


class ScheduledNoteData(TypedDict):
    version: Literal[1]
    kind: Literal["board"]
    product: Literal["Note"]
    frame: MessageData


class ScheduledRotationData(TypedDict):
    version: Literal[1]
    kind: Literal["rotation"]
    definition: rotation_json.RotationData


def product(value: PublicationContent) -> str | None:
    """Return the product admitted by the typed content codec."""
    if type(value) is NoteMessage:
        return "Note"
    if isinstance(value, BoardRotation):
        return value.product
    return "Flagship"


MAX_ROTATION_BYTES = 240 * 1024


class PublicationContentError(ValueError):
    def __init__(self) -> None:
        super().__init__("invalid_publication_content")


def decode(value: object) -> PublicationContent:
    try:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if type(value) is not dict:
            return LogicalMessage.from_json(text)
        data = cast(dict[object, object], value)
        if "kind" not in data:
            return LogicalMessage.from_json(text)
        if data["kind"] == "board":
            if (
                set(data) != {"version", "kind", "product", "frame"}
                or type(data["version"]) is not int
                or data["version"] != 1
                or data["product"] != "Note"
            ):
                raise PublicationContentError()
            return NoteMessage.from_data(data["frame"])
        if (
            set(data) != {"version", "kind", "definition"}
            or type(data["version"]) is not int
            or data["version"] != 1
            or data["kind"] != "rotation"
        ):
            raise PublicationContentError()
        definition = json.dumps(
            data["definition"], ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        if len(definition.encode()) > MAX_ROTATION_BYTES:
            raise PublicationContentError()
        rotation = rotation_json.from_json(definition, product=None)
        if len(rotation.entries) > 120:
            raise PublicationContentError()
        return rotation
    except ValueError, TypeError, OverflowError, RecursionError:
        raise PublicationContentError() from None


def encode(value: PublicationContent) -> MessageData | ScheduledNoteData | ScheduledRotationData:
    if type(value) is LogicalMessage:
        return value.to_data()
    if type(value) is NoteMessage:
        return {"version": 1, "kind": "board", "product": "Note", "frame": value.to_data()}
    if type(value) is not BoardRotation or len(value.entries) > 120:
        raise PublicationContentError()
    definition = rotation_json.to_json(value)
    if len(definition.encode()) > MAX_ROTATION_BYTES:
        raise PublicationContentError()
    return {
        "version": 1,
        "kind": "rotation",
        "definition": cast(rotation_json.RotationData, json.loads(definition)),
    }
