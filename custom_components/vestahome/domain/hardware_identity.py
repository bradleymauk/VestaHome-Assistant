"""Copied manufacturer identity, independent of mutable network addresses."""

import re


def identity_key(value: object) -> str:
    """Comparison only; validation remains board_identity's responsibility."""
    if type(value) is not str:
        raise ValueError("invalid_board_id")
    return value.strip().replace("-", "").casefold()


def board_identity(value: object) -> str:
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value.strip()) is None:
        raise ValueError("invalid_board_id")
    return value.strip()
