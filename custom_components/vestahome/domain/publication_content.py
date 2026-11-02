"""Typed scheduled content; a rotation never decodes as one logical board."""

import json

from . import rotation_json
from .message import LogicalMessage
from .rotations import BoardRotation

MAX_ROTATION_BYTES = 240 * 1024


class PublicationContentError(ValueError):
    def __init__(self):
        super().__init__("invalid_publication_content")


def decode(value):
    try:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if type(value) is not dict or "kind" not in value:
            return LogicalMessage.from_json(text)
        if (
            set(value) != {"version", "kind", "definition"}
            or type(value["version"]) is not int
            or value["version"] != 1
            or value["kind"] != "rotation"
        ):
            raise PublicationContentError()
        definition = json.dumps(
            value["definition"], ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        if len(definition.encode()) > MAX_ROTATION_BYTES:
            raise PublicationContentError()
        rotation = rotation_json.from_json(definition)
        if len(rotation.entries) > 120:
            raise PublicationContentError()
        return rotation
    except ValueError, TypeError, OverflowError, RecursionError:
        raise PublicationContentError() from None


def encode(value):
    if type(value) is LogicalMessage:
        return json.loads(value.to_json())
    if type(value) is not BoardRotation or len(value.entries) > 120:
        raise PublicationContentError()
    definition = rotation_json.to_json(value)
    if len(definition.encode()) > MAX_ROTATION_BYTES:
        raise PublicationContentError()
    return dict(version=1, kind="rotation", definition=json.loads(definition))
