"""Private native-to-logical decoder; UI/HA consumers never interpret codes."""

import json

from ._native_values import NATIVE_VALUES
from .const import MAX_RESPONSE_BYTES
from .domain.message import LogicalMessage
from .errors import BoardTypeMismatch, LocalApiError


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
