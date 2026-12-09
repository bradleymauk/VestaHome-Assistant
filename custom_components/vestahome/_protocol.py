"""Private Local API encoding/decoding; UI/HA consumers never interpret codes."""

import json
from types import MappingProxyType

from ._native_values import NATIVE_VALUES
from .const import MAX_RESPONSE_BYTES
from .domain.message import (
    NOTE_COLUMNS,
    NOTE_ROWS,
    LogicalMessage,
    NoteMessage,
    _reject_constant,
    _unique_object,
)
from .domain.values import COLUMNS, ROWS
from .errors import BoardTypeMismatch, InvalidPublishMessage, LocalApiError
from .transition_options import validate_note_transition, validate_transition

_LOCAL_CODES = MappingProxyType(
    {name: code for code, name in NATIVE_VALUES.items()} | {"Heart": 62}
)


def publication_payload(message, *, strategy=None, step_interval_ms=None, step_size=None):
    """Encode a complete captured frame using the physical device contract."""
    if type(message) is NoteMessage:
        return encode_note_message(
            message, strategy=strategy, step_interval_ms=step_interval_ms, step_size=step_size
        )
    return encode_message(
        message, strategy=strategy, step_interval_ms=step_interval_ms, step_size=step_size
    )


def encode_message(
    message: LogicalMessage, *, strategy=None, step_interval_ms=None, step_size=None
) -> bytes:
    """Validate all logical input before constructing a private Local API body."""
    if not isinstance(message, LogicalMessage) or any(
        value not in _LOCAL_CODES for row in message.bits for value in row
    ):
        raise InvalidPublishMessage()
    validate_transition(strategy=strategy, step_interval_ms=step_interval_ms, step_size=step_size)
    return _encode_payload(message, strategy, step_interval_ms, step_size)


def _encode_payload(message, strategy, step_interval_ms, step_size):
    matrix = [[_LOCAL_CODES[value] for value in row] for row in message.bits]
    payload = matrix
    if strategy is not None:
        payload = {"characters": matrix, "strategy": strategy}
        if step_interval_ms:
            payload["step_interval_ms"] = step_interval_ms
        if step_size is not None:
            payload["step_size"] = step_size
    return json.dumps(payload, separators=(",", ":")).encode("ascii")


def decode_message(payload: bytes) -> LogicalMessage:
    """Accept only a complete supported Flagship read, with safe errors."""
    return LogicalMessage(_decode_bits(payload, note=False))


def encode_note_message(
    message: NoteMessage, *, strategy=None, step_interval_ms=None, step_size=None
) -> bytes:
    """Encode exactly one Note with optional single-Note transition settings."""
    if not isinstance(message, NoteMessage) or any(
        value not in _LOCAL_CODES for row in message.bits for value in row
    ):
        raise InvalidPublishMessage()
    validate_note_transition(
        strategy=strategy, step_interval_ms=step_interval_ms, step_size=step_size
    )
    return _encode_payload(message, strategy, step_interval_ms, step_size)


def decode_note_message(payload: bytes) -> NoteMessage:
    """Read a complete Note and interpret its special glyph as Heart."""
    return NoteMessage(_decode_bits(payload, note=True))


def _decode_bits(payload, *, note):
    try:
        if len(payload) > MAX_RESPONSE_BYTES:
            raise ValueError()
        matrix = json.loads(
            payload, object_pairs_hook=_unique_object, parse_constant=_reject_constant
        )
        # Verified physical firmware can wrap reads; keep Cloud/error objects rejected.
        if type(matrix) is dict and set(matrix) == {"message"}:
            matrix = matrix["message"]
        if type(matrix) is not list or len(matrix) not in (NOTE_ROWS, ROWS):
            raise ValueError()
        note_layout = len(matrix) == NOTE_ROWS
        width = NOTE_COLUMNS if note_layout else COLUMNS
        if any(type(row) is not list or len(row) != width for row in matrix):
            raise ValueError()
        if any(
            type(code) is not int or code not in NATIVE_VALUES for row in matrix for code in row
        ):
            raise ValueError()
        if note_layout != note:
            raise BoardTypeMismatch()
        return tuple(
            tuple(
                "Heart" if note and code == _LOCAL_CODES["Heart"] else NATIVE_VALUES[code]
                for code in row
            )
            for row in matrix
        )
    except ValueError, RecursionError, UnicodeError:
        raise LocalApiError() from None
