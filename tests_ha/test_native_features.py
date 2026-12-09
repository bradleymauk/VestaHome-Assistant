"""Native entity/action/calendar/trigger registration; isolated Linux HA only."""

import asyncio
import json
import threading
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import device_registry, entity_registry
from homeassistant.setup import async_setup_component

from custom_components.vestahome import calendar as native_calendar
from custom_components.vestahome import native_actions
from custom_components.vestahome.activity import CONTEXT, DEFAULTS, OPTION, SOURCE, emit
from custom_components.vestahome.const import DOMAIN
from custom_components.vestahome.device_trigger import async_attach_trigger, async_get_triggers
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.native_action_result import CAPTURE
from custom_components.vestahome.native_board_events import EVENT
from custom_components.vestahome.native_status import owner as status_owner
from custom_components.vestahome.publish_action_dispatch import ACTION_ORIGIN
from custom_components.vestahome.publish_actions_host import setup_publish_actions
from tests_ha.test_entities import loaded as loaded
from tests_ha.test_playground import playground as playground


@pytest.fixture
async def native_carrier(hass, playground, monkeypatch):
    """Fake only the connected transport; HA auth/service/script owners are real."""
    owner = hass.data[DATA_KEY]
    target = str(uuid4())
    state = NS(
        calls=[],
        contexts=[],
        origins=[],
        lost=False,
        private=False,
        after_get=None,
        prepared={},
        cancel_execute=False,
    )

    async def request(_actor, payload, check):
        check()
        data = json.loads(payload)
        op = data["op"]
        state.calls.append(op)
        if op == "policy":
            result = dict(collection=str(uuid4()))
        elif op == "targets":
            result = dict(targets=[dict(id=target)])
        elif op in {"get", "rotation_get"}:
            result = dict(
                name="Synthetic saved",
                message=json.loads(LogicalMessage.blank().to_json()),
                private=state.private,
                available=True,
                definition={},
            )
            if op == "rotation_get":
                result["revision"] = "1"
            if state.after_get:
                await state.after_get()
        elif op.endswith("publish_prepare"):
            result = dict(permit="synthetic-permit", **state.prepared)
        elif op.endswith("publish_execute"):
            state.contexts.append(CONTEXT.get())
            state.origins.append(ACTION_ORIGIN.get())
            if state.cancel_execute:
                raise asyncio.CancelledError()
            if state.lost:
                raise OSError("Synthetic lost execute response")
            result = dict(state="running" if op.startswith("rotation_") else "published")
        elif op.endswith("publish_original"):
            result = dict(state="uncertain")
        else:
            raise AssertionError(op)
        check()
        return json.dumps(dict(result=result))

    binding = NS(available=(), native={})
    virtual = NS(identity=target, native=playground.entry_id)
    with monkeypatch.context() as changes:
        changes.setattr(owner, "connected_library", NS(request=request, library=owner))
        changes.setattr(owner, "connected_schedules", NS(bindings=lambda: binding))
        changes.setattr(owner, "assistant_playground", lambda: virtual, raising=False)
        yield state


async def invoke(hass, playground, *, service="publish_saved_board", user_id=None):
    field = "rotation_id" if service == "start_rotation" else "saved_board_id"
    return await hass.services.async_call(
        DOMAIN,
        service,
        {"config_entry_id": playground.entry_id, field: str(uuid4())},
        blocking=True,
        return_response=True,
        context=Context(user_id=user_id),
    )


@pytest.mark.parametrize("administrator", [False, True])
async def test_native_real_service_admission_and_context(
    hass, playground, native_carrier, administrator
):
    user = hass.data["vestahome_test_principals"][administrator][0]
    if not administrator:
        with pytest.raises(Unauthorized):
            await invoke(hass, playground, user_id=user.id)
        assert native_carrier.calls == []
        return
    result = await invoke(hass, playground, user_id=user.id)
    assert result["outcome"] == "published" and result["retry_safe"] is False
    assert native_carrier.contexts[0].user_id == user.id
    assert native_carrier.contexts[0].id
    assert CONTEXT.get() is None and not ACTION_ORIGIN.get()


async def test_native_revocation_and_private_content_never_execute(
    hass, playground, native_carrier
):
    user = hass.data["vestahome_test_principals"][True][0]

    async def revoke():
        await hass.auth.async_update_user(user, group_ids=[])

    native_carrier.after_get = revoke
    try:
        result = await invoke(hass, playground, user_id=user.id)
        assert result["outcome"] == "blocked"
        assert "publish_prepare" not in native_carrier.calls
    finally:
        await hass.auth.async_update_user(user, group_ids=[GROUP_ID_ADMIN])
    native_carrier.after_get, native_carrier.private = None, True
    result = await invoke(hass, playground, user_id=user.id)
    assert result["outcome"] == "blocked"
    assert "publish_execute" not in native_carrier.calls


async def test_native_lost_reply_is_original_only(hass, playground, native_carrier):
    native_carrier.lost = True
    result = await invoke(hass, playground)
    assert result["outcome"] == "uncertain" and not result["retry_safe"]
    assert native_carrier.calls.count("publish_execute") == 1
    assert native_carrier.calls.count("publish_original") == 1


async def test_native_real_context_ancestry_suppresses_nested_scripts_and_rotation(
    hass, playground, native_carrier
):
    host = setup_publish_actions(hass)
    root = Context()
    host.dispatcher.remember(root)
    child = Context(parent_id=root.id)
    data = {"config_entry_id": playground.entry_id, "saved_board_id": str(uuid4())}
    result = await hass.services.async_call(
        DOMAIN, "publish_saved_board", data, blocking=True, return_response=True, context=child
    )
    assert result["outcome"] == "published" and native_carrier.origins == [True]
    result = await hass.services.async_call(
        DOMAIN,
        "start_rotation",
        {"config_entry_id": playground.entry_id, "rotation_id": str(uuid4())},
        blocking=True,
        return_response=True,
        context=Context(parent_id=root.id),
    )
    assert (
        result["outcome"] == "blocked" and result["reason"] == "publish_action_rotation_unsupported"
    )
    assert "rotation_publish_execute" not in native_carrier.calls
    assert not ACTION_ORIGIN.get()


async def test_native_script_response_variable_and_real_cause(hass, playground, native_carrier):
    captured = []

    async def capture(call):
        captured.append(call)

    hass.services.async_register("synthetic", "capture_native_result", capture)
    assert await async_setup_component(
        hass,
        "script",
        {
            "script": {
                "native_response": {
                    "sequence": [
                        {
                            "action": "vestahome.publish_saved_board",
                            "data": {
                                "config_entry_id": playground.entry_id,
                                "saved_board_id": str(uuid4()),
                            },
                            "response_variable": "native_result",
                        },
                        {
                            "action": "synthetic.capture_native_result",
                            "data": {"outcome": "{{ native_result.outcome }}"},
                        },
                    ]
                }
            }
        },
    )
    origin = Context()
    await hass.services.async_call("script", "native_response", {}, blocking=True, context=origin)
    assert len(captured) == 1 and captured[0].data["outcome"] == "published"
    publication = native_carrier.contexts[0]
    assert publication.id and (
        publication.id == captured[0].context.id
        or publication.parent_id == captured[0].context.parent_id
    )


async def test_native_status_owner_retires_on_unload_and_reloads_fresh(hass, playground):
    from custom_components.vestahome.native_status import owner

    prior = owner(hass, playground)
    assert await hass.config_entries.async_unload(playground.entry_id)
    assert not prior.current()
    assert await hass.config_entries.async_setup(playground.entry_id)
    current = owner(hass, playground)
    assert current is not prior and current.current()


@pytest.mark.parametrize("playground", ["before_start"], indirect=True)
async def test_native_initial_metadata_waits_until_ha_started(hass, playground, monkeypatch):
    from custom_components.vestahome.native_status import owner

    status = owner(hass, playground)
    read = AsyncMock(return_value={"rotation": "idle", "next_publication": None})
    monkeypatch.setattr(status, "read", read)
    assert not status.last_update_success
    read.assert_not_awaited()
    await hass.async_start()
    await hass.async_block_till_done()
    read.assert_awaited_once()
    assert status.last_update_success and status.data["rotation"] == "idle"


async def test_native_publication_listener_updates_only_on_ha_loop(hass, playground, monkeypatch):
    from homeassistant.core import is_callback

    from custom_components.vestahome.native_status import owner

    status = owner(hass, playground)
    loop_thread = threading.get_ident()
    calls = []

    def update():
        assert threading.get_ident() == loop_thread
        calls.append(status.published)

    monkeypatch.setattr(status, "async_update_listeners", update)
    assert is_callback(status.publication) and is_callback(status.push)
    hass.bus.async_fire("vestahome_published", {"entry_id": playground.entry_id})
    await hass.async_block_till_done()
    assert len(calls) == 1 and calls[0] is not None
    hass.bus.async_fire("vestahome_published", {"entry_id": "other"})
    await hass.async_block_till_done()
    assert len(calls) == 1


@pytest.mark.parametrize("playground", ["before_start"], indirect=True)
async def test_native_initial_metadata_unload_cancels_pending_started_callback(
    hass, playground, monkeypatch
):
    from custom_components.vestahome.native_status import owner

    status = owner(hass, playground)
    read = AsyncMock()
    monkeypatch.setattr(status, "read", read)
    assert await hass.config_entries.async_unload(playground.entry_id)
    await hass.async_start()
    await hass.async_block_till_done()
    read.assert_not_awaited()
    assert not status.current()


async def test_native_status_calendar_and_response_action(hass, loaded, playground):
    registry = entity_registry.async_get(hass)
    for entry in (loaded[0], playground):
        for key in (
            "connection_status",
            "last_observation",
            "last_publication",
            "rotation",
            "next_publication",
        ):
            identity = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
            assert identity is not None
            assert hass.states.get(identity) is not None
        calendar = registry.async_get_entity_id("calendar", DOMAIN, f"{entry.entry_id}_schedule")
        assert calendar is not None
        result = await hass.services.async_call(
            DOMAIN,
            "refresh_board",
            {"config_entry_id": entry.entry_id},
            blocking=True,
            return_response=True,
        )
        assert result["outcome"] == "refreshed"
        assert result["operation_id"]
        state = hass.states.get(calendar)
        assert state is not None
        assert state.attributes["supported_features"] == 0


async def test_device_trigger_works_with_activity_recording_disabled(hass, playground):
    registry = device_registry.async_get(hass)
    device = registry.async_get_device_by_identifier(
        (DOMAIN, playground.entry_id), playground.entry_id
    )
    assert device is not None
    triggers = await async_get_triggers(hass, device.id)
    assert {"published", "observed", "schedule_skipped"} <= {row["type"] for row in triggers}
    invoked = AsyncMock()
    remove = await async_attach_trigger(
        hass,
        {"device_id": device.id, "type": "observed"},
        invoked,
        {"trigger_data": {}, "variables": {}},
    )
    try:
        hass.config_entries.async_update_entry(
            playground, options={**playground.options, OPTION: dict.fromkeys(DEFAULTS, False)}
        )
        emit(hass, playground.entry_id, "observed")
        await hass.async_block_till_done()
        invoked.assert_awaited_once()
        assert (
            invoked.await_args.args[0]["trigger"]["event"].data["entry_id"] == playground.entry_id
        )
    finally:
        remove()


async def test_real_automation_attaches_device_trigger_without_activity_recording(hass, playground):
    device = device_registry.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, playground.entry_id), playground.entry_id
    )
    assert device is not None
    captured = []

    async def capture(call):
        captured.append(call)

    hass.services.async_register("synthetic", "capture_native_trigger", capture)
    hass.config_entries.async_update_entry(
        playground, options={**playground.options, OPTION: dict.fromkeys(DEFAULTS, False)}
    )
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": [
                {
                    "id": "native-observed-qualification",
                    "alias": "Native observed qualification",
                    "triggers": [
                        {
                            "trigger": "device",
                            "domain": DOMAIN,
                            "device_id": device.id,
                            "type": "observed",
                        }
                    ],
                    "actions": [
                        {
                            "action": "synthetic.capture_native_trigger",
                            "data": {"entry_id": "{{ trigger.event.data.entry_id }}"},
                        }
                    ],
                }
            ]
        },
    )
    await hass.async_block_till_done()
    entity_id = "automation.native_observed_qualification"
    assert hass.states.get(entity_id).state == "on"
    hass.bus.async_fire(EVENT, {"entry_id": str(uuid4()), "kind": "observed"})
    emit(hass, playground.entry_id, "published")
    await hass.async_block_till_done()
    assert not captured
    context = Context()
    emit(hass, playground.entry_id, "observed", context=context)
    await hass.async_block_till_done()
    assert len(captured) == 1
    assert captured[0].data == {"entry_id": playground.entry_id}
    assert captured[0].context.parent_id == context.id
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": entity_id}, blocking=True
    )
    emit(hass, playground.entry_id, "observed")
    await hass.async_block_till_done()
    assert len(captured) == 1


@pytest.mark.parametrize("service", ["publish_saved_board", "start_rotation"])
@pytest.mark.parametrize("review", ["quiet", "conflict"])
async def test_native_review_required_never_executes_or_looks_up_an_original(
    hass, playground, native_carrier, service, review
):
    native_carrier.prepared = (
        {"quiet_blocked": True} if review == "quiet" else {"active_run": str(uuid4())}
    )
    result = await invoke(hass, playground, service=service)
    assert result["outcome"] == "blocked" and result["reason"] == "review_required"
    assert result["retry_safe"] is False
    prefix = "rotation_" if service == "start_rotation" else ""
    assert native_carrier.calls.count(prefix + "publish_prepare") == 1
    assert prefix + "publish_execute" not in native_carrier.calls
    assert prefix + "publish_original" not in native_carrier.calls


@pytest.mark.parametrize("service", ["publish_saved_board", "start_rotation"])
async def test_native_cancel_restores_service_task_context_without_replay(
    hass, playground, native_carrier, monkeypatch, service
):
    original = native_actions.execute
    restored = []

    def snapshot():
        return CONTEXT.get(), SOURCE.get(), CAPTURE.get(), ACTION_ORIGIN.get()

    async def tracked(*args, **kwargs):
        before = snapshot()
        try:
            return await original(*args, **kwargs)
        finally:
            restored.append((before, snapshot()))

    monkeypatch.setattr(native_actions, "execute", tracked)
    native_carrier.cancel_execute = True
    with pytest.raises(asyncio.CancelledError):
        await invoke(hass, playground, service=service)
    assert len(restored) == 1 and restored[0][0] == restored[0][1]
    prefix = "rotation_" if service == "start_rotation" else ""
    assert native_carrier.calls.count(prefix + "publish_execute") == 1
    assert prefix + "publish_original" not in native_carrier.calls


@pytest.mark.parametrize("service", ["publish_saved_board", "start_rotation"])
async def test_native_entry_unload_during_source_read_refuses_prepare(
    hass, playground, native_carrier, service
):
    async def unload():
        assert await hass.config_entries.async_unload(playground.entry_id)

    native_carrier.after_get = unload
    result = await invoke(hass, playground, service=service)
    assert result["outcome"] == "blocked" and not result["retry_safe"]
    assert result["reason"] == "connected_unauthorized"
    assert not any(
        op.endswith(("publish_prepare", "publish_execute", "publish_original"))
        for op in native_carrier.calls
    )


async def test_native_trigger_filters_target_and_kind_and_detaches(hass, playground):
    device = device_registry.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, playground.entry_id), playground.entry_id
    )
    assert device is not None
    invoked = AsyncMock()
    remove = await async_attach_trigger(
        hass,
        {"device_id": device.id, "type": "observed"},
        invoked,
        {"trigger_data": {}, "variables": {}},
    )
    try:
        hass.bus.async_fire(EVENT, {"entry_id": "another-entry", "kind": "observed"})
        hass.bus.async_fire(EVENT, {"entry_id": playground.entry_id, "kind": "schedule_skipped"})
        await hass.async_block_till_done()
        invoked.assert_not_awaited()
        origin = Context()
        hass.bus.async_fire(
            EVENT, {"entry_id": playground.entry_id, "kind": "observed"}, context=origin
        )
        await hass.async_block_till_done()
        invoked.assert_awaited_once()
        assert invoked.await_args.args[0]["trigger"]["event"].context is origin
    finally:
        remove()
    hass.bus.async_fire(EVENT, {"entry_id": playground.entry_id, "kind": "observed"})
    await hass.async_block_till_done()
    invoked.assert_awaited_once()


async def test_native_calendar_rejects_late_result_after_entry_unload(
    hass, playground, monkeypatch
):
    status_owner(hass, playground).async_set_updated_data({"next_publication": None})
    calendar = native_calendar.BoardScheduleCalendar(hass, playground)
    entered, release = asyncio.Event(), asyncio.Event()
    start = datetime(2030, 1, 1, tzinfo=UTC)

    async def held(*_args):
        entered.set()
        await release.wait()
        return [{"start": start, "end": start + timedelta(minutes=1), "uid": "synthetic"}]

    monkeypatch.setattr(native_calendar, "calendar_events", held)
    task = hass.async_create_task(calendar.async_get_events(hass, start, start + timedelta(days=1)))
    try:
        await entered.wait()
        assert not task.done()
        assert await hass.config_entries.async_unload(playground.entry_id)
    finally:
        release.set()
        with pytest.raises(HomeAssistantError) as failure:
            await task
        assert failure.value.translation_key == "schedule_calendar_unavailable"
    assert not calendar.available


async def test_native_calendar_projection_error_is_private_and_does_not_refresh_board(
    hass, playground, monkeypatch
):
    status_owner(hass, playground).async_set_updated_data({"next_publication": None})
    calendar = native_calendar.BoardScheduleCalendar(hass, playground)
    projection = AsyncMock(side_effect=ValueError("synthetic-private-schedule-content"))
    refresh = AsyncMock()
    monkeypatch.setattr(native_calendar, "calendar_events", projection)
    monkeypatch.setattr(playground.runtime_data, "async_request_refresh", refresh)
    start = datetime(2030, 1, 1, tzinfo=UTC)
    with pytest.raises(HomeAssistantError) as failure:
        await calendar.async_get_events(hass, start, start + timedelta(days=1))
    assert failure.value.translation_key == "schedule_calendar_unavailable"
    assert "synthetic-private-schedule-content" not in str(failure.value)
    projection.assert_awaited_once_with(hass, playground.entry_id, start, start + timedelta(days=1))
    refresh.assert_not_awaited()
