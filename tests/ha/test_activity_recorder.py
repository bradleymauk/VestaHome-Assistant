"""Verify product-specific Activity attribution in HA's disposable Recorder."""

import json

import pytest
from homeassistant.components.recorder.util import session_scope
from homeassistant.core import Context
from homeassistant.helpers import entity_registry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_recorder_block_till_done,
)
from sqlalchemy import text

from custom_components.vestahome.activity import EVENT, emit, entity_for
from custom_components.vestahome.note_playground import TARGET_ID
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
