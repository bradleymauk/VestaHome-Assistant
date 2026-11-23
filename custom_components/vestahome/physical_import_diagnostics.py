"""Closed, failure-only import diagnostics; no request data or exception text."""

import logging
from dataclasses import dataclass

from .domain.library import LibraryError

_LOGGER = logging.getLogger(__name__)
_REASONS = frozenset(
    {
        "connected_policy_changed",
        "connected_unauthorized",
        "connected_library_changed",
        "shared_board_registry_changed",
        "shared_settings_unavailable",
        "physical_import_unavailable",
        "physical_import_limit",
        "physical_import_collision",
        "physical_import_operation_exists",
        "physical_import_operation_mismatch",
        "physical_import_recovery_required",
        "native_board_edit_unavailable",
        "invalid_library_request",
    }
)


@dataclass(slots=True, repr=False)
class ImportTrace:
    """One loop-owned request, including its retained task and delivery guards."""

    phase: str = "authority"
    retained: bool = False
    reported: bool = False

    def failure(self, error, *, delivery=False):
        if self.reported:
            return
        self.reported = True
        reason = (
            error.code
            if type(error) is LibraryError and type(error.code) is str and error.code in _REASONS
            else "other"
        )
        _LOGGER.warning(
            "Physical import failed: phase=%s reason=%s retention_confirmed=%s",
            "delivery" if delivery else self.phase,
            reason,
            self.retained,
        )
