"""Board-free onboarding and real authenticated virtual commands, without devices."""

import asyncio
import json
import threading
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.const import CONF_PLAYGROUND, PLAYGROUND_UNIQUE_ID
from custom_components.vestahome.domain.assistant_playground import assistant_playground_identity
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import OperationBusy
from custom_components.vestahome.gateway_shared_settings import BoardBindings
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.playground_presentation import AssistantPlaygroundTarget
from custom_components.vestahome.websocket import (
    CAPABILITIES_COMMAND,
    REFRESH_COMMAND,
    SEND_COMMAND,
    _snapshot,
)
from tests.ha.test_library_host import connected
from tests.ha.test_websocket import dispatch
from tests.ha.ws_helpers import connection


def bind_native_playground(library, entry, changes):
    """Use one synthetic installation for native target review and calendar discovery."""
    settings = library.shared_settings
    if settings is None:
        # Keep the real collection, actor, coordinator and execution checks. The
        # unpaired test installation has no physical profiles or settings file.
        context = (uuid4().hex, uuid4().hex, library.service._startup_collection)

        async def read(admission):
            admission()
            return SimpleNamespace(
                context=context, document=lambda: dict(coordinator=context[0], boards=[])
            )

        host = SimpleNamespace(
            store=SimpleNamespace(context=context),
            read=read,
            closed=False,
            paused=False,
            execution_epoch=0,
        )
        settings = SimpleNamespace(host=host)
        changes.setattr(library, "shared_settings", settings)
    identity = assistant_playground_identity(settings.host.store.context[0])
    virtual = AssistantPlaygroundTarget(identity, entry.entry_id, "Heart")
    binding = BoardBindings({}, frozenset())
    provisioning = SimpleNamespace(host=SimpleNamespace(current_bindings=lambda: binding))
    changes.setattr(library, "board_provisioning", provisioning)
    changes.setattr(library, "connected_schedules", SimpleNamespace(bindings=lambda: binding))
    changes.setattr(library, "assistant_playground", lambda: virtual, raising=False)
    return identity


@pytest.fixture
async def playground(hass, request):
    if getattr(request, "param", None) == "before_start":
        from homeassistant.core import CoreState

        hass.state = CoreState.not_running
    entry = MockConfigEntry(
        domain="vestahome",
        title="Playground",
        unique_id=PLAYGROUND_UNIQUE_ID,
        data={CONF_PLAYGROUND: True},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.vestahome.coordinator.async_verify_connection") as verify:
        assert await hass.config_entries.async_setup(entry.entry_id)
        verify.assert_not_called()
    # Installed Note setup already owns first use of the shared publication store.
    state, entries = await hass.data[DATA_KEY].service.async_history_metadata()
    assert state.revision == 0 and not entries
    yield entry
    if entry.state is ConfigEntryState.LOADED:
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_playground_publication_runs_its_selected_script_after_virtual_ack(hass, playground):
    from homeassistant.helpers import entity_registry

    from custom_components.vestahome.publish_action_settings import baseline
    from custom_components.vestahome.publish_actions_host import setup_publish_actions

    registry = entity_registry.async_get(hass)
    script = registry.async_get_or_create(
        "script", "script", "playground_action", suggested_object_id="playground_action"
    )
    hass.states.async_set(script.entity_id, "off")
    calls = []

    async def action(call):
        from custom_components.vestahome.domain.publication import PublishStatus

        assert playground.runtime_data.publish_status == PublishStatus.ACKNOWLEDGED
        calls.append(call)

    hass.services.async_register("script", "turn_on", action)
    host = setup_publish_actions(hass)
    host.save(
        playground.entry_id,
        baseline(None),
        dict(version=1, registry_id=script.id, entity_id=script.entity_id),
        lambda: None,
    )
    await playground.runtime_data.async_publish(LogicalMessage.blank())
    await asyncio.gather(*tuple(host.dispatcher.tasks))
    assert len(calls) == 1
    assert calls[0].data["entity_id"] == script.entity_id
    assert calls[0].data["variables"]["vestahome"]["entry_id"] == playground.entry_id
    await playground.runtime_data.async_request_refresh()
    assert len(calls) == 1


async def test_playground_flow_has_no_credentials_and_creates_exactly_one_entry(hass):
    with patch("custom_components.vestahome.config_flow.async_verify_connection") as verify:
        menu = await hass.config_entries.flow.async_init(
            "vestahome", context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            menu["flow_id"], {"next_step_id": "playground"}
        )
        assert result["step_id"] == "playground" and not result["data_schema"].schema
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        await hass.async_block_till_done()
        assert result["type"] is FlowResultType.CREATE_ENTRY
        entry = result["result"]
        assert entry.data == {CONF_PLAYGROUND: True}
        assert "playground_room_setup_complete" not in entry.options
        assert entry.unique_id == PLAYGROUND_UNIQUE_ID
        assert entry.state is ConfigEntryState.LOADED
        menu = await hass.config_entries.flow.async_init(
            "vestahome", context={"source": SOURCE_USER}
        )
        duplicate = await hass.config_entries.flow.async_configure(
            menu["flow_id"], {"next_step_id": "playground"}
        )
        assert duplicate["type"] is FlowResultType.ABORT
        assert len(hass.config_entries.async_entries("vestahome")) == 1
        verify.assert_not_called()
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_playground_does_not_offer_connection_reconfiguration(hass, playground):
    result = await hass.config_entries.flow.async_init(
        "vestahome", context={"source": SOURCE_RECONFIGURE, "entry_id": playground.entry_id}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "playground_entry"


async def test_virtual_publish_refresh_reload_never_contacts_a_provider(hass, playground):
    target = LogicalMessage([["Heart"] * 22 for _ in range(6)])
    with (
        patch("custom_components.vestahome.coordinator.async_publish_message") as publish,
        patch("custom_components.vestahome.coordinator.async_verify_connection") as verify,
    ):
        client, replies = connection(hass)
        client.async_handle({"id": 1, "type": CAPABILITIES_COMMAND})
        assert replies[0]["result"]["boards"] == [
            {
                "entry_id": playground.entry_id,
                "name": "Playground Assistant",
                "product": "Flagship",
                "virtual": True,
            }
        ]
        client, replies = connection(hass)
        result = await dispatch(
            hass,
            client,
            replies,
            {
                "id": 1,
                "type": SEND_COMMAND,
                "operation": str(uuid4()),
                "entry_id": playground.entry_id,
                "message": target.to_json(),
                "strategy": "row",
                "step_size": 2,
            },
        )
        assert result["success"]
        expected = {"strategy": "row", "step_size": 2}
        assert _snapshot(playground.runtime_data)["playground_transition"] == expected
        hint = playground.runtime_data.visual_transition
        hint["step_size"] = 99
        assert playground.runtime_data.visual_transition == expected
        client, replies = connection(hass)
        refreshed = await dispatch(
            hass,
            client,
            replies,
            {"id": 1, "type": REFRESH_COMMAND, "entry_id": playground.entry_id},
        )
        assert refreshed["result"]["current"] == json.loads(target.to_json())
        assert refreshed["result"]["virtual"] is True
        assert refreshed["result"]["readback_status"] == "idle"
        assert refreshed["result"]["playground_transition"] is None
        owner = hass.data[DATA_KEY]
        items = (await connected(owner, "items"))["entries"]
        assert [(item["name"], item["is_original"]) for item in items] == [("Color field", True)]
        assert await hass.config_entries.async_reload(playground.entry_id)
        assert playground.runtime_data.data == target
        assert playground.runtime_data.visual_transition is None
        assert hass.data[DATA_KEY] is owner and owner.service.state == "ready"
        publish.assert_not_called()
        verify.assert_not_called()


async def test_virtual_nonadmin_and_invalid_transition_cannot_change_current(hass, playground):
    for admin, updates, code in (
        (False, {}, "unauthorized"),
        (True, {"strategy": "PRIVATE"}, "invalid_transition"),
    ):
        client, replies = connection(hass, admin=admin)
        result = await dispatch(
            hass,
            client,
            replies,
            {
                "id": 1,
                "type": SEND_COMMAND,
                "operation": str(uuid4()),
                "entry_id": playground.entry_id,
                "message": LogicalMessage.blank().to_json(),
                **updates,
            },
        )
        assert result["error"]["code"] == code
    assert playground.runtime_data._snapshot.revision == 0


async def test_visual_hint_normalizes_optional_none_and_survives_failed_replacement(
    hass, playground
):
    from custom_components.vestahome.playground import PlaygroundUnavailable

    coordinator = playground.runtime_data
    target = LogicalMessage([["A"] * 22 for _ in range(6)])
    await coordinator.async_publish(target, strategy=None, step_size=None, step_interval_ms=None)
    assert coordinator.visual_transition == {}
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._history.repository
    )
    with patch.object(repository, "_before_commit", side_effect=OSError("synthetic")):
        with pytest.raises(PlaygroundUnavailable):
            await coordinator.async_publish(LogicalMessage.blank(), strategy="row", step_size=2)
    assert coordinator.data == target
    assert coordinator.visual_transition == {}


async def test_virtual_lost_commit_reply_requires_explicit_refresh_not_replay(hass, playground):
    coordinator = playground.runtime_data
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._history.repository
    )
    target = LogicalMessage([["Green"] * 22 for _ in range(6)])
    with patch.object(repository, "_after_commit", side_effect=OSError("synthetic")):
        client, replies = connection(hass)
        result = await dispatch(
            hass,
            client,
            replies,
            {
                "id": 1,
                "type": SEND_COMMAND,
                "operation": str(uuid4()),
                "entry_id": playground.entry_id,
                "message": target.to_json(),
            },
        )
    assert result["error"]["code"] == "playground_unavailable"
    assert coordinator.data == LogicalMessage.blank()
    assert coordinator.visual_transition is None
    client, replies = connection(hass)
    refreshed = await dispatch(
        hass, client, replies, {"id": 1, "type": REFRESH_COMMAND, "entry_id": playground.entry_id}
    )
    assert refreshed["success"] and coordinator.data == target
    assert coordinator._snapshot.revision == 1
    assert coordinator.visual_transition is None
    assert str(coordinator.publish_status) == "idle"


async def test_cancelled_virtual_caller_keeps_gate_and_unload_waits_for_commit(hass, playground):
    coordinator = playground.runtime_data
    repository = await hass.async_add_executor_job(
        lambda: hass.data[DATA_KEY].service._history.repository
    )
    entered, release = threading.Event(), threading.Event()
    target = LogicalMessage([["Blue"] * 22 for _ in range(6)])

    def held(_connection):
        entered.set()
        if not release.wait(5):
            raise RuntimeError("synthetic release timeout")

    with patch.object(repository, "_before_commit", new=held):
        task = asyncio.create_task(coordinator.async_publish(target))
        try:
            async with asyncio.timeout(2):
                while not entered.is_set():
                    await asyncio.sleep(0.001)
            assert coordinator.visual_transition is None
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            with pytest.raises(OperationBusy):
                await coordinator.async_publish(LogicalMessage.blank())
            closing = asyncio.create_task(hass.config_entries.async_unload(playground.entry_id))
            await asyncio.sleep(0)
            assert not closing.done()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
            if "closing" in locals():
                assert await closing
    owner = hass.data[DATA_KEY]
    assert owner.service.state == "ready"
    assert (await owner.service.async_get_playground()).message == target
    assert await hass.config_entries.async_setup(playground.entry_id)
    assert playground.runtime_data.data == target
