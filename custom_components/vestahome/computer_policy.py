"""Access checks and content-free diagnostics for installed computer roles."""

import logging

from .domain.connected_access import ROLES

AUTHORITY_REFRESH_SCOPES = (
    "computers",
    "library",
    "schedules",
    "history",
    "boards",
    "note_library",
    "note_history",
    "note_schedules",
    "note_current",
)
MAX_POLICY_BYTES = 262144
_LOGGER = logging.getLogger(__name__)


def _io_failure(stage, error):
    # Fixed operation names and numeric codes, without paths or exception text.
    code, native = error.errno, getattr(error, "winerror", 0)
    _LOGGER.error(
        "Policy I/O failure: stage=%s code=%d native=%d",
        stage,
        code if type(code) is int else 0,
        native if type(native) is int else 0,
    )


def allows(snapshot, token, user, capability=None):
    if (
        snapshot is None
        or snapshot.get("version") != 2
        or snapshot["restore_pending"]
        or capability not in {None, "publishing", "scheduling"}
    ):
        return False
    rows = [
        row
        for row in snapshot["computers"].values()
        if row["token"] == token and row["user"] == user and row["approved"]
    ]
    if len(rows) != 1:
        return False
    group = rows[0]["group"]
    return snapshot["groups"].get(snapshot["aliases"].get(group, group)) in ROLES
