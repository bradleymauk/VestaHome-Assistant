"""Serve package-owned code only; all private board data stays on authenticated WS."""

from pathlib import Path

from aiohttp import web
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.components.panel_custom import async_register_panel
from homeassistant.setup import async_when_setup

from .frontend_revision import asset_revision

STATIC_URL = "/vestahome-static"
CARD_RESOURCE_URL = f"{STATIC_URL}/index.js"
WORKSPACE_LOADER_URL = f"{STATIC_URL}/workspace-loader.js"
WORKSPACE_REVISION_URL = "/vestahome-frontend-revision"
_WORKSPACE_IMPORT_RETRIES = 3
_SETUP_KEY = "vestahome_frontend"


class DashboardCardModule(HomeAssistantView):
    """Load the same versioned module graph from the stable dashboard resource."""

    url = CARD_RESOURCE_URL
    name = "vestahome:dashboard-card-module"
    requires_auth = False

    def __init__(self, module_url):
        self._source = f'import "{module_url}";\n'

    async def get(self, _request):
        return web.Response(
            text=self._source,
            content_type="text/javascript",
            headers={"Cache-Control": "no-store"},
        )


class WorkspaceRevision(HomeAssistantView):
    """Expose the current public asset identity to an already open panel."""

    url = WORKSPACE_REVISION_URL
    name = "vestahome:workspace-revision"
    requires_auth = False

    def __init__(self, revision):
        self.revision = revision

    async def get(self, _request):
        return web.Response(text=self.revision, headers={"Cache-Control": "no-store"})


def async_schedule_frontend(hass):
    """Do not force an HTTP/frontend server into headless installations or tests."""
    if _SETUP_KEY in hass.data:
        return
    hass.data[_SETUP_KEY] = {"registered": False}
    async_when_setup(hass, "frontend", async_register_frontend)


async def async_register_frontend(hass, _component):
    state = hass.data[_SETUP_KEY]
    if state["registered"]:
        return
    directory = Path(__file__).parent / "frontend"
    revision = await hass.async_add_executor_job(asset_revision, directory)
    versioned_url = f"{STATIC_URL}/{revision}"
    hass.http.register_view(DashboardCardModule(f"{versioned_url}/dashboard-card.js"))
    hass.http.register_view(WorkspaceRevision(revision))
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(versioned_url, str(directory), False),
            # A failed ES module (including a relative import) can stay failed
            # in the browser's module map. Retry the full graph at a fresh root.
            *(
                StaticPathConfig(f"{versioned_url}-retry-{attempt}", str(directory), False)
                for attempt in range(1, _WORKSPACE_IMPORT_RETRIES + 1)
            ),
            StaticPathConfig(STATIC_URL, str(directory), False),
        ]
    )
    await async_register_panel(
        hass,
        frontend_url_path="vestahome",
        webcomponent_name="vestahome-workspace-loader",
        sidebar_title="VestaHome",
        sidebar_icon="mdi:alpha-v-box-outline",
        module_url=WORKSPACE_LOADER_URL,
        require_admin=True,
    )
    state["registered"] = True
