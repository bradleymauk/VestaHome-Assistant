"""Private Local API encoding/decoding; UI/HA consumers never interpret codes."""

import json
from types import MappingProxyType

from ._native_values import NATIVE_VALUES
from .const import MAX_RESPONSE_BYTES, MAX_TRANSITION_INTEGER
from .domain.message import LogicalMessage
from .errors import BoardTypeMismatch, InvalidPublishMessage, InvalidTransition, LocalApiError

_LOCAL_CODES = MappingProxyType({name: code for code, name in NATIVE_VALUES.items()})
_STRATEGIES = (
    "column",
    "reverse-column",
    "edges-to-center",
    "row",
    "diagonal",
    "random",
)


def encode_message(
    message: LogicalMessage, *, strategy=None, step_interval_ms=None, step_size=None
) -> bytes:
    """Validate all logical input before constructing a private Local API body."""
    if not isinstance(message, LogicalMessage) or any(
        value not in _LOCAL_CODES for row in message.bits for value in row
    ):
        raise InvalidPublishMessage()
    if strategy is None:
        if step_interval_ms is not None or step_size is not None:
            raise InvalidTransition()
    elif type(strategy) is not str or strategy not in _STRATEGIES:
        raise InvalidTransition()
    for value, minimum in ((step_interval_ms, 0), (step_size, 1)):
        if value is not None and (
            type(value) is not int or not minimum <= value <= MAX_TRANSITION_INTEGER
        ):
            raise InvalidTransition()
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
    try:
        if len(payload) > MAX_RESPONSE_BYTES:
            raise ValueError()
        matrix = json.loads(payload)
        if type(matrix) is not list or len(matrix) not in (3, 6):
            raise ValueError()
        width = 15 if len(matrix) == 3 else 22
        if any(type(row) is not list or len(row) != width for row in matrix):
            raise ValueError()
        if any(
            type(code) is not int or code not in NATIVE_VALUES for row in matrix for code in row
        ):
            raise ValueError()
        if len(matrix) == 3:
            raise BoardTypeMismatch()
        return LogicalMessage(tuple(tuple(NATIVE_VALUES[code] for code in row) for row in matrix))
    except ValueError, RecursionError, UnicodeError:
        raise LocalApiError() from None
