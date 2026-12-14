"""Shared Board Management and room-setup WebSocket lease and safe errors."""

from .board_settings_host import ERRORS

LEASE = "vestahome_board_settings_request"


class _Lease:
    def __init__(self):
        self.active = True

    def __call__(self):
        self.active = False


def _error(connection, message_id, code):
    connection.send_error(
        message_id,
        code if code in ERRORS else "settings_unavailable",
        "Board settings were not confirmed. Reload Settings before saving again.",
    )
