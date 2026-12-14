"""Exercise the native issue registry with synthetic storage admission results."""

from homeassistant.helpers import issue_registry

from custom_components.vestahome.const import DOMAIN
from custom_components.vestahome.library_repairs import (
    report_role_admission,
    report_storage_admission,
)


async def test_library_repair_persists_until_confirmed_admission(hass):
    issues = issue_registry.async_get(hass)
    issue_id = "library_storage_admission"
    report_storage_admission(hass, "library_busy")
    assert issues.async_get_issue(DOMAIN, issue_id) is None

    report_storage_admission(hass, "unsupported_library_schema")
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == issue_id
    assert not issue.is_fixable
    assert issue.translation_placeholders is None

    report_storage_admission(hass, "library_busy")
    assert issues.async_get_issue(DOMAIN, issue_id) is issue
    report_storage_admission(hass, None)
    assert issues.async_get_issue(DOMAIN, issue_id) is None


async def test_role_store_repair_is_independent_of_database_admission(hass):
    issues = issue_registry.async_get(hass)
    issue_id = "library_role_admission"
    report_role_admission(hass, "connected_unauthorized")
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    report_role_admission(hass, "connected_role_store_unavailable")
    report_storage_admission(hass, None)
    assert issues.async_get_issue(DOMAIN, issue_id) is not None
    report_role_admission(hass, None)
    assert issues.async_get_issue(DOMAIN, issue_id) is None
