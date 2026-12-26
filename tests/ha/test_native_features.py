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
from homeassistant.helpers import area_registry, device_registry, entity_registry
from homeassistant.setup import async_setup_component

from custom_components.vestahome import calendar as native_calendar
from custom_components.vestahome import native_actions
from custom_components.vestahome.activity import (
    CONTEXT,
    DEFAULTS,
    NOTE_OPTION,
    OPTION,
    SOURCE,
    emit,
)
from custom_components.vestahome.board_settings_host import board_visibility_stamp
from custom_components.vestahome.const import DOMAIN
from custom_components.vestahome.device_trigger import async_attach_trigger, async_get_triggers
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.native_action_result import CAPTURE
from custom_components.vestahome.native_board_events import EVENT
from custom_components.vestahome.native_status import owner as status_owner
from custom_components.vestahome.publish_action_dispatch import ACTION_ORIGIN
from custom_components.vestahome.publish_actions_host import setup_publish_actions
from tests.ha.test_entities import loaded as loaded
from tests.ha.test_playground import playground as playground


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
        # Background Library work still binds refresh listeners to the real repository
        # and authority store while these service calls use the synthetic transport.
        changes.setattr(owner.connected_library, "request", request)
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
    # The initial metadata refresh also notifies listeners. Let it settle
    # before counting notifications from a single publication.
    await hass.async_block_till_done()
    assert status.published is None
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


async def test_calendar_status_preserves_native_values_and_device_identity(hass, playground):
    from custom_components.vestahome.note_playground import STORAGE_KEY

    registry = entity_registry.async_get(hass)
    note = hass.data[STORAGE_KEY]
    now = datetime.now(UTC)
    future = now + timedelta(hours=3)
    for virtual_note in (False, True):
        status = status_owner(hass, playground, note=virtual_note)
        unique = f"{playground.entry_id}_{'note_schedule' if virtual_note else 'schedule'}"
        key = registry.async_get_entity_id("calendar", DOMAIN, unique)
        assert key is not None
        original = registry.async_get(key)
        stamp = (
            (note, note.visibility_epoch)
            if virtual_note
            else board_visibility_stamp(hass, playground.entry_id)
        )
        for label, upcoming, marker, running, paused, raw in (
            ("none_scheduled", None, None, False, False, "off"),
            ("scheduled", future, None, False, False, "off"),
            ("in_progress", future, now - timedelta(seconds=5), False, False, "on"),
            ("in_progress", None, None, True, False, "off"),
            ("paused", None, None, False, True, "off"),
        ):
            status.async_set_updated_data(
                {
                    "visible": True,
                    "visibility_stamp": stamp,
                    "next_publication": upcoming,
                    "rotation": "running" if running else "idle",
                    "all_paused": paused,
                    "current_start": marker,
                }
            )
            await hass.async_block_till_done()
            state = hass.states.get(key)
            assert state.state == raw
            assert state.attributes["schedule_status"] == label
            row = registry.async_get(key)
            assert row.translation_key == (
                "schedule" if label == "none_scheduled" else f"schedule_{label}"
            )
            assert (row.device_id, row.unique_id) == (original.device_id, unique)
        status.async_set_update_error(RuntimeError("synthetic schedule failure"))
        await hass.async_block_till_done()
        assert hass.states.get(key).state == "unavailable"


def set_empty_status(hass, playground):
    status_owner(hass, playground).async_set_updated_data(
        {
            "next_publication": None,
            "rotation": "idle",
            "visibility_stamp": board_visibility_stamp(hass, playground.entry_id),
        }
    )


async def test_empty_status_preserves_timestamp_identity_and_user_preferences(hass, playground):
    registry = entity_registry.async_get(hass)

    def identity(key):
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{playground.entry_id}_{key}")
        assert entity_id is not None
        return entity_id

    for prefix in ("", "note_"):
        timestamp = registry.async_get(identity(f"{prefix}next_publication"))
        assert timestamp.entity_category == "diagnostic"
        assert timestamp.hidden_by == "integration"
        assert registry.async_get(identity(f"{prefix}next_publication_summary")).hidden_by is None

    timestamp = identity("next_publication")
    summary = identity("next_publication_summary")
    set_empty_status(hass, playground)
    assert hass.states.get(summary).state == "None scheduled"
    assert hass.states.get(timestamp).state == "unknown"
    assert hass.states.get(identity("rotation")).state == "idle"
    registry.async_update_entity(timestamp, name="My trigger time", hidden_by=None)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(playground.entry_id)
    await hass.async_block_till_done()
    assert identity("next_publication") == timestamp
    assert identity("next_publication_summary") == summary
    assert registry.async_get(timestamp).name == "My trigger time"
    assert registry.async_get(timestamp).hidden_by is None


async def test_native_status_calendar_and_response_action(hass, loaded, playground):
    registry = entity_registry.async_get(hass)
    for entry in (loaded[0], playground):
        for key in (
            "connection_status",
            "last_observation",
            "last_publication",
            "rotation",
            "next_publication",
            "next_publication_summary",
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


@pytest.mark.parametrize("loaded", ["Flagship", "Note"], indirect=True)
async def test_calendar_names_follow_exact_devices_and_entry_titles(hass, loaded, playground):
    from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
    from custom_components.vestahome.playground_presentation import board_display_name

    registry = device_registry.async_get(hass)
    entities = entity_registry.async_get(hass)
    cases = (
        (loaded[0], loaded[0].entry_id, "Test board", "Gallery"),
        (playground, playground.entry_id, "Playground Assistant", "Wall"),
        (playground, NOTE_HISTORY_TARGET, "Playground Assistant Note", "Desk"),
    )
    identities = {}
    areas = {}

    def check(entry, target, expected):
        note = target == NOTE_HISTORY_TARGET
        device = registry.async_get_device_by_identifier((DOMAIN, target), entry.entry_id)
        unique = f"{entry.entry_id}_{'note_schedule' if note else 'schedule'}"
        calendar = entities.async_get_entity_id("calendar", DOMAIN, unique)
        assert entities.async_get(calendar).device_id == device.id
        assert device.area_id == areas[target]
        identity = device.id, device.area_id, calendar
        assert identities.setdefault(target, identity) == identity
        assert hass.states.get(calendar).attributes["friendly_name"] == expected
        assert board_display_name(hass, entry, note=note) == expected
        assert (device.name_by_user or device.name) == expected

    await hass.async_block_till_done()
    for entry, target, _, alias in cases:
        device = registry.async_get_device_by_identifier((DOMAIN, target), entry.entry_id)
        areas[target] = area_registry.async_get(hass).async_create(f"Synthetic {alias}").id
        registry.async_update_device(device.id, area_id=areas[target])
    await hass.async_block_till_done()
    for entry, target, default, _ in cases:
        check(entry, target, default)
    for entry, target, _, alias in cases:
        registry.async_update_device(identities[target][0], name_by_user=alias)
        await hass.async_block_till_done()
        check(entry, target, alias)
    hass.config_entries.async_update_entry(playground, title="New service")
    await hass.async_block_till_done()
    for entry, target, _, alias in cases:
        check(entry, target, alias)
    registry.async_update_device(identities[playground.entry_id][0], name_by_user=None)
    await hass.async_block_till_done()
    check(playground, playground.entry_id, "New service")
    check(playground, NOTE_HISTORY_TARGET, "Desk")
    note_device, _, calendar = identities[NOTE_HISTORY_TARGET]
    entities.async_update_entity(calendar, name="Custom calendar")
    registry.async_update_device(note_device, name_by_user="New desk")
    await hass.async_block_till_done()
    assert entities.async_get(calendar).name == "Custom calendar"
    assert board_display_name(hass, playground, note=True) == "New desk"
    assert await hass.config_entries.async_reload(playground.entry_id)
    await hass.async_block_till_done()
    assert entities.async_get(calendar).name == "Custom calendar"
    assert entities.async_get(calendar).device_id == note_device
    check(loaded[0], loaded[0].entry_id, "Gallery")
    entities.async_update_entity(calendar, name=None)
    await hass.async_block_till_done()
    check(playground, playground.entry_id, "New service")
    check(playground, NOTE_HISTORY_TARGET, "New desk")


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


async def test_playground_siblings_filter_live_events_with_both_activity_feeds_off(
    hass, playground
):
    from custom_components.vestahome.activity import deliver_publication, preferences
    from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
    from custom_components.vestahome.publication_activity import PublicationActivity
    from custom_components.vestahome.publication_events import PublicationEvents

    disabled = dict.fromkeys(DEFAULTS, False)
    hass.config_entries.async_update_entry(
        playground, options={**playground.options, OPTION: disabled, NOTE_OPTION: disabled}
    )
    await hass.async_block_till_done()
    registry = device_registry.async_get(hass)
    targets = [playground.entry_id, NOTE_HISTORY_TARGET]
    device_ids, actions, removers = {}, {}, []

    async def assert_live_routing():
        # Drain each event separately. Swapping two kinds would still give
        # every callback one invocation if both events shared a single drain.
        for target, kind in actions:
            origin = Context()
            if kind == "published":
                with CONTEXT.set(origin):
                    PublicationEvents(hass, target, virtual=True).emit(
                        str(uuid4()), kind, activity=False
                    )
            else:
                emit(hass, target, kind, context=origin, note=target == NOTE_HISTORY_TARGET)
            await hass.async_block_till_done()
            for route, invoked in actions.items():
                if route != (target, kind):
                    invoked.assert_not_awaited()
                    continue
                invoked.assert_awaited_once()
                event = invoked.await_args.args[0]["trigger"]["event"]
                assert event.data["entry_id"] == target
                if target == NOTE_HISTORY_TARGET:
                    assert event.data["config_entry_id"] == playground.entry_id
                if target == NOTE_HISTORY_TARGET or kind != "published":
                    assert event.data["kind"] == kind
                assert event.context is origin
                invoked.reset_mock()

    try:
        for target in targets:
            device = registry.async_get_device_by_identifier((DOMAIN, target), playground.entry_id)
            assert device is not None
            device_ids[target] = device.id
            result = await hass.services.async_call(
                DOMAIN,
                "refresh_board",
                {"device_id": device.id},
                blocking=True,
                return_response=True,
            )
            assert result["outcome"] == "refreshed"
            for kind in ("published", "rotation_started"):
                actions[target, kind] = AsyncMock()
                removers.append(
                    await async_attach_trigger(
                        hass,
                        {"device_id": device.id, "type": kind},
                        actions[target, kind],
                        {"trigger_data": {}, "variables": {}},
                    )
                )
        assert len(set(device_ids.values())) == 2
        await assert_live_routing()
        # Leave the automations attached across entry reload. A retained Activity
        # handoff from before reload is never a fresh publication or a new run.
        occurred = datetime.now(UTC).isoformat()
        retained = [
            PublicationActivity(str(uuid4()), playground.entry_id, note, "manual", occurred)
            for note in (False, True)
        ]
        assert await hass.config_entries.async_reload(playground.entry_id)
        await hass.async_block_till_done()
        for target, identity in device_ids.items():
            device = registry.async_get_device_by_identifier((DOMAIN, target), playground.entry_id)
            assert device is not None and device.id == identity
            assert (
                preferences(playground, NOTE_OPTION if target == NOTE_HISTORY_TARGET else OPTION)
                == disabled
            )
        for record in retained:
            assert deliver_publication(hass, record)
        hass.bus.async_fire(
            EVENT,
            dict(entry_id=NOTE_HISTORY_TARGET, config_entry_id=str(uuid4()), kind="published"),
        )
        await hass.async_block_till_done()
        for invoked in actions.values():
            invoked.assert_not_awaited()
        await assert_live_routing()
    finally:
        for remove in removers:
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
    set_empty_status(hass, playground)
    calendar = native_calendar.BoardScheduleCalendar(hass, playground)
    assert calendar.available
    entered, release = asyncio.Event(), asyncio.Event()
    start = datetime(2030, 1, 1, tzinfo=UTC)

    async def held(*_args):
        entered.set()
        await release.wait()
        return [
            dict(
                start=start,
                end=start + timedelta(minutes=1),
                uid="synthetic",
                private=False,
                author=None,
                repeat="once",
                publication_type="board",
            )
        ]

    monkeypatch.setattr(native_calendar, "calendar_events", held)
    task = hass.async_create_task(calendar.async_get_events(hass, start, start + timedelta(days=1)))
    try:
        await asyncio.wait_for(entered.wait(), 2)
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
    set_empty_status(hass, playground)
    calendar = native_calendar.BoardScheduleCalendar(hass, playground)
    assert calendar.available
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
