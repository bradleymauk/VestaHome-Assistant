"""Expose actionable Library admission failures through native HA Repairs."""

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry

from .const import DOMAIN

_STORAGE_ISSUE = "library_storage_admission"
_ROLES_ISSUE = "library_role_admission"
_ACTIONABLE = frozenset(
    {"invalid_library_store", "library_upgrade_failed", "unsupported_library_schema"}
)


@callback
def report_storage_admission(hass: HomeAssistant, error: str | None) -> None:
    """Keep the issue through transient failures and clear it on verified admission."""
    _report(hass, _STORAGE_ISSUE, error, _ACTIONABLE)


@callback
def report_role_admission(hass: HomeAssistant, error: str | None) -> None:
    """Prompt for backup recovery only when the existing role store cannot be read."""
    _report(hass, _ROLES_ISSUE, error, frozenset({"connected_role_store_unavailable"}))


def _report(
    hass: HomeAssistant, issue_id: str, error: str | None, actionable: frozenset[str]
) -> None:
    if error is None:
        issue_registry.async_delete_issue(hass, DOMAIN, issue_id)
    elif error in actionable:
        issue_registry.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=issue_registry.IssueSeverity.ERROR,
            translation_key=issue_id,
        )
