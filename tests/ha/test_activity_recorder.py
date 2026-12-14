"""Verify product-specific Activity attribution in HA's disposable Recorder."""

import json
from uuid import UUID, uuid4

import pytest
from homeassistant.components.recorder.util import session_scope
from homeassistant.core import Context
from homeassistant.helpers import entity_registry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_recorder_block_till_done,
)
from sqlalchemy import text

from custom_components.vestahome.activity import EVENT, emit, entity_for
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.note_playground import STORAGE_KEY, TARGET_ID
from tests.ha.test_playground import playground as playground


@pytest.fixture
def mock_recorder_before_hass(recorder_db_url):
    """Prepare the pinned Recorder fixture's database before HA starts."""


def read_publication_activity(hass):
    with session_scope(hass=hass, read_only=True) as session:
        rows = session.execute(
            text(
                "SELECT event_data.shared_data FROM events "
                "JOIN event_types USING (event_type_id) "
                "JOIN event_data USING (data_id) WHERE event_types.event_type = :event"
            ),
            {"event": EVENT},
        ).scalars()
        return [event for payload in rows if (event := json.loads(payload))["kind"] == "published"]


async def test_recorder_persists_only_typed_activity_metadata(hass, recorder_mock, playground):
    # HA requires Recorder's registry listener before any integration listener.
    recorder = recorder_mock
    registry = entity_registry.async_get(hass)
    expected = {}
    for note, target in ((False, playground.entry_id), (True, TARGET_ID)):
        entity = entity_for(hass, playground.entry_id, note=note)
        assert entity is not None
        device = registry.async_get(entity).device_id
        assert device
        expected[target] = {
            "version": 1,
            "device_id": device,
            "entry_id": target,
            "kind": "published",
            "entity_id": entity,
            "source": "manual",
        }
        emit(hass, target, "published", source="manual", context=Context(), note=note)

    await async_recorder_block_till_done(hass)
    events = await recorder.async_add_executor_job(read_publication_activity, hass)
    assert len(events) == len(expected)
    assert {event["entry_id"]: event for event in events} == expected


async def test_recorder_receives_activity_from_real_virtual_commits(
    hass, recorder_mock, playground
):
    owner = hass.data[DATA_KEY]
    delivery = owner.service.publication_activity
    await playground.runtime_data.async_publish(LogicalMessage.blank())
    note = hass.data[STORAGE_KEY]
    command = {
        "op": "publish_execute",
        "collection": str(uuid4()),
        "operation": str(uuid4()),
        "revision": (await note.snapshot())["revision"],
        "frame": NoteMessage.blank(),
    }

    async def admitted():
        pass

    committed = await note.publication(command, "a" * 64, admitted)
    assert committed["receipt"]["committed"]
    await note.publication({**command, "op": "publish_original"}, "a" * 64, admitted)
    delivery.wake()
    while delivery.task is not None:
        await delivery.task
    await async_recorder_block_till_done(hass)
    events = await recorder_mock.async_add_executor_job(read_publication_activity, hass)
    assert len(events) == 2
    assert {event["entry_id"] for event in events} == {playground.entry_id, TARGET_ID}
    assert len({event["activity_id"] for event in events}) == 2
    assert all(
        UUID(event["activity_id"]).version == 4 and event["occurred_utc"] for event in events
    )
