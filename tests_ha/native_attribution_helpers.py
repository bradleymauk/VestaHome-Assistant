"""Real HA managers/executors with synthetic principals and provider boundaries."""

import json
import warnings
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from aiohttp.test_utils import make_mocked_request
from aiohttp.web_exceptions import NotAppKeyWarning
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.http import current_request

from custom_components.vestahome import async_setup
from custom_components.vestahome.board_settings_host import DATA_KEY as SETTINGS_KEY
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_host import DATA_KEY, async_setup_library
from tests_ha.test_websocket import dispatch
from tests_ha.ws_helpers import connection

DOMAIN = "vestahome"
DATA = {
    "origin": "http://synthetic.invalid:7000",
    "api_key": "synthetic-private-key",
    "board_id": "synthetic_board_id",
}


@contextmanager
def requesting(user):
    """Inject only HA's trusted request boundary, never a browser-supplied user ID."""
    request = None
    if user is not None:
        request = make_mocked_request("POST", "/api/config/config_entries/flow")
        # HA 2026.10.1 uses this string key. Expect only aiohttp's warning from
        # this synthetic assignment; keep all other warnings fatal.
        # aiohttp warns only on the first use of a string key in the process.
        with warnings.catch_warnings(record=True) as emitted:
            warnings.simplefilter("always", NotAppKeyWarning)
            request["hass_user"] = user
        assert all(
            type(value.message) is NotAppKeyWarning and "RequestKey" in str(value.message)
            for value in emitted
        )
    token = current_request.set(request)
    try:
        yield
    finally:
        current_request.reset(token)


class NativeLifecycle:
    def __init__(self, hass, creator, reviewer, nonadmin):
        self.hass, self.creator, self.reviewer, self.nonadmin = hass, creator, reviewer, nonadmin

    @property
    def owner(self):
        return self.hass.data[DATA_KEY]

    async def rows(self):
        return await self.owner.service._call(self.owner.service.attribution_store.snapshot) or ()

    async def create(self, user, *, virtual=False):
        with requesting(user):
            menu = await self.hass.config_entries.flow.async_init(
                DOMAIN, context={"source": SOURCE_USER, "user_id": "forged-browser-actor"}
            )
            step = "playground" if virtual else "board"
            form = await self.hass.config_entries.flow.async_configure(
                menu["flow_id"], {"next_step_id": step}
            )
            values = (
                {}
                if virtual
                else {**DATA, "name": "Synthetic board", "appearance": "Black", "polling": False}
            )
            result = await self.hass.config_entries.flow.async_configure(form["flow_id"], values)
            await self.hass.async_block_till_done()
        assert result["type"] is FlowResultType.CREATE_ENTRY
        entry = result["result"]
        assert entry.state is ConfigEntryState.LOADED
        return entry

    async def command(self, user, action="read", settings=None):
        await self.hass.async_block_till_done()
        observer = self.owner.native_room_observer
        if observer is not None:
            # Registry setup now also creates the native Activity source. HA's
            # idle helper excludes this retained task; settle its real metadata
            # invalidation before this fixture submits an independent action.
            await observer.drain()
        client, responses = connection(self.hass, user=user)
        command = {"id": 1, "type": "vestahome/board_management", "action": action}
        if settings is not None:
            command["settings"] = json.dumps(settings)
        return await dispatch(self.hass, client, responses, command)

    async def reopen_library(self):
        """Reopen the private worker/files, not a simulated whole HA restart."""
        await self.owner.async_stop(None)
        self.hass.data.pop(DATA_KEY)
        return await async_setup_library(self.hass)

    async def add_future_schedule(self, entry):
        store = self.owner.service._schedules
        state = await self.owner.service._call(store.initialize)
        now = datetime.now(UTC)
        payload = {
            "op": "create",
            "request_id": str(uuid4()),
            "store_id": state["store_id"],
            "generation": str(state["generation"]),
            "id": str(uuid4()),
            "definition": {
                "target_id": entry.entry_id,
                "local": (now + timedelta(days=1))
                .replace(tzinfo=None)
                .isoformat(timespec="minutes"),
                "repeat": "once",
                "message": json.loads(LogicalMessage.blank().to_json()),
                "options": {},
            },
        }
        await self.owner.service._call(partial(store.mutate, payload, now, "UTC"))


@pytest.fixture
async def native(hass):
    directory = Path(hass.config.config_dir).resolve()
    assert directory.is_relative_to(Path(__file__).resolve().parents[1] / "artifacts/ha-tests")
    creator = await hass.auth.async_create_user("Synthetic creator", group_ids=[GROUP_ID_ADMIN])
    reviewer = await hass.auth.async_create_user("Synthetic reviewer", group_ids=[GROUP_ID_ADMIN])
    nonadmin = await hass.auth.async_create_user("Synthetic viewer", group_ids=[])
    for user in (creator, reviewer, nonadmin):
        await hass.auth.async_create_refresh_token(user, client_id="https://synthetic.invalid/")
    assert creator.is_admin and reviewer.is_admin and not nonadmin.is_admin
    with (
        patch(
            "custom_components.vestahome.config_flow.async_verify_connection",
            return_value=LogicalMessage.blank(),
        ),
        patch(
            "custom_components.vestahome.coordinator.async_verify_connection",
            return_value=LogicalMessage.blank(),
        ),
        patch(
            "custom_components.vestahome.coordinator.async_publish_message",
            side_effect=AssertionError("Native lifecycle tests must never publish."),
        ) as publish,
        patch(
            "custom_components.vestahome.board_setup_flow.async_activate",
            side_effect=AssertionError("Native lifecycle tests must never enable the API."),
        ) as enable,
        patch(
            "custom_components.vestahome.board_setup_flow.async_check_origin",
            side_effect=AssertionError("Native lifecycle tests must never probe the network."),
        ) as probe,
    ):
        assert await async_setup(hass, {})
        fixture = NativeLifecycle(hass, creator, reviewer, nonadmin)
        try:
            yield fixture
        finally:
            try:
                for entry in hass.config_entries.async_entries(DOMAIN):
                    if entry.state is ConfigEntryState.LOADED:
                        assert await hass.config_entries.async_unload(entry.entry_id)
            finally:
                try:
                    await hass.data[SETTINGS_KEY].async_stop()
                finally:
                    await fixture.owner.async_stop(None)
            publish.assert_not_awaited()
            enable.assert_not_awaited()
            probe.assert_not_awaited()
