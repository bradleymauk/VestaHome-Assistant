"""Host the public discovery marker and isolated pending enrollment intake."""

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.setup import async_when_setup

from .discovery import PATH, RESPONSE
from .guided_enrollment import STATE_KEY as ENROLLMENT_KEY
from .guided_enrollment import PendingEnrollments
from .guided_enrollment_http import (
    EnrollmentClaimView,
    EnrollmentIdentityView,
    EnrollmentProofView,
    PendingEnrollmentView,
)
from .guided_enrollment_store import EnrollmentStore
from .guided_gateway_http import GuidedGatewayView
from .library_host import DATA_KEY as LIBRARY_KEY

_KEY = "vestahome_discovery"


def async_schedule_discovery(hass):
    """Register only after HTTP setup; never start a server for discovery."""
    if _KEY in hass.data:
        return
    hass.data[_KEY] = {"registered": False, "ready": False}
    async_when_setup(hass, "http", _async_register)


async def _async_register(hass, _component):
    state = hass.data[_KEY]
    if not state["registered"]:
        hass.http.register_view(DiscoveryView(hass))
        hass.http.register_view(PendingEnrollmentView(hass, lambda: hass.data.get(ENROLLMENT_KEY)))
        hass.http.register_view(EnrollmentProofView(hass, lambda: hass.data.get(ENROLLMENT_KEY)))
        hass.http.register_view(EnrollmentIdentityView(hass, lambda: hass.data.get(ENROLLMENT_KEY)))
        hass.http.register_view(EnrollmentClaimView(hass, lambda: hass.data.get(ENROLLMENT_KEY)))
        hass.http.register_view(GuidedGatewayView(hass, lambda: hass.data.get(ENROLLMENT_KEY)))
        state["registered"] = True


async def async_set_discovery_ready(hass, ready):
    """Only completed integration setup may expose presence; stop always denies."""
    state = hass.data[_KEY]
    if ready != state["ready"]:
        if ready:
            from homeassistant.components import persistent_notification

            notification_id = "vestahome_pair_request"

            def notify(pending):
                library = hass.data.get(LIBRARY_KEY)
                if library is not None:
                    library.refresh_changes.notify(("computers",))
                if pending:
                    persistent_notification.async_create(
                        hass,
                        "[Review pairing requests in VestaHome Assistant]"
                        "(/vestahome#settings/vestahome)",
                        title="VestaHome pairing request",
                        notification_id=notification_id,
                    )
                else:
                    persistent_notification.async_dismiss(hass, notification_id)

            records = PendingEnrollments(
                store=EnrollmentStore(
                    hass.config.path("vestahome-guided-requests", "requests.sqlite3"),
                    hass.async_add_executor_job,
                ),
                notify=notify,
            )
            await records.restore()
            hass.data[ENROLLMENT_KEY] = records
        else:
            hass.data.pop(ENROLLMENT_KEY, None)
    state["ready"] = ready


class DiscoveryView(HomeAssistantView):
    """Expose only a constant package/protocol marker without authentication."""

    url = PATH
    name = "api:vestahome:discovery"
    requires_auth = False

    def __init__(self, hass):
        self._hass = hass

    async def get(self, _request):
        ready = self._hass.data.get(_KEY, {}).get("ready", False)
        if self._hass.is_stopping or not ready:
            return web.Response(status=503, headers={"Cache-Control": "no-store"})
        return web.Response(
            body=RESPONSE,
            content_type="application/json",
            headers={"Cache-Control": "no-store"},
        )
