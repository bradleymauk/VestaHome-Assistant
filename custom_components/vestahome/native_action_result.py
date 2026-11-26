"""Ephemeral terminal notification borrowed by a native action, never a receipt."""

from contextvars import ContextVar

CAPTURE = ContextVar("vestahome_native_action_result", default=None)


def record(entry_id, outcome):
    captured = CAPTURE.get()
    if captured is not None and captured["entry_id"] == entry_id:
        captured.setdefault("outcome", outcome)
