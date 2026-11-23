"""Closed failure-only carrier diagnostics; never log submitted values."""

import json
import logging

from .domain.library import LibraryError

_LOGGER = logging.getLogger(__name__)
_OPERATIONS = frozenset(
    {
        "policy",
        "prepare",
        "execute",
        "reconcile",
        "physical_board_import_review",
        "physical_board_import_commit",
        "physical_board_import_original",
    }
)
_COMMANDS = frozenset(
    {
        "rotation_move",
        "rotation_save",
        "rotation_delete",
        "rotation_restore",
        "move",
        "reorder_categories",
    }
)
_REASONS = frozenset(
    {
        "invalid_operation",
        "invalid_rotation",
        "invalid_library_request",
        "connected_unauthorized",
        "connected_policy_changed",
        "connected_library_changed",
        "stale_generation",
        "stale_revision",
        "unknown_rotation",
        "unknown_rotation_category",
        "unavailable_rotation_source",
        "empty_rotation",
        "library_busy",
        "native_board_edit_unavailable",
        "physical_import_unavailable",
        "physical_import_recovery_required",
        "shared_board_registry_changed",
    }
)


def failure(payload, error, phase):
    """A failure is observable without publishing its request or exception text."""
    operation, command = "other", "other"
    try:
        value = json.loads(payload)
        if type(value) is dict:
            op, change = value.get("op"), value.get("command")
            if type(op) is str and op in _OPERATIONS:
                operation = op
            if type(change) is str and change in _COMMANDS:
                command = change
    except ValueError, TypeError, UnicodeError, RecursionError:
        pass
    reason = (
        error.code
        if isinstance(error, LibraryError) and type(error.code) is str and error.code in _REASONS
        else "other"
    )
    _LOGGER.warning(
        "Gateway request failed: phase=%s operation=%s command=%s reason=%s",
        phase if phase in {"admission", "dispatch", "delivery"} else "other",
        operation,
        command,
        reason,
    )
