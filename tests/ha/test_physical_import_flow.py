"""Real HA native import flow/registry owners; isolated harness only, never installed HA."""

import json
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import area_registry, device_registry

from custom_components.vestahome import async_setup_entry as actual_setup_entry
from custom_components.vestahome.board_native import NativeBoards, apply_initial_settings
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.physical_import import (
    OPTION,
    release_flow,
    reserve_flow,
    take_flow,
)
from custom_components.vestahome.shared_board_application import PENDING

VERIFY = "custom_components.vestahome.config_flow.async_verify_connection"


async def test_browser_cannot_assert_internal_import_source_or_payload(hass):
    with patch(VERIFY) as verify:
        result = await hass.config_entries.flow.async_init(
            "vestahome",
            context={"source": SOURCE_IMPORT},
            data={
                "profile": {"board_id": "forged"},
                "credential": {"local_api_key": "synthetic-unused-key"},
            },
        )
    assert result["type"] is FlowResultType.ABORT
    verify.assert_not_called()
    assert hass.config_entries.async_entries("vestahome") == []


@pytest.mark.parametrize("with_room", [True, False])
async def test_owner_import_saves_held_native_entry_and_existing_device_room_projection(
    hass, with_room
):
    area = area_registry.async_get(hass).async_create("Synthetic Office")
    operation = str(uuid4())
    profile = dict(
        board_id="synthetic-source-board",
        name="Synthetic imported board",
        location=area.name if with_room else "Not set",
        endpoint="http://192.0.2.2",
        appearance="White",
        special_bit="Degree",
        room=dict(id=area.id, revision="a" * 64) if with_room else None,
        room_selection="selected" if with_room else "none",
    )
    receipt = dict(
        operation=operation,
        actor="b" * 64,
        collection=str(uuid4()),
        fingerprint="c" * 64,
        profile=profile,
        target=None,
        status="held",
    )
    binding = AsyncMock()
    permit = reserve_flow(
        hass,
        lambda: None,
        dict(
            profile=profile,
            credential=dict(local_api_key="synthetic-source-key", enablement_token=None),
            receipt=receipt,
        ),
        verify=binding,
    )
    context = dict(source=SOURCE_IMPORT, vestahome_import_permit=permit)
    assert "synthetic-source-key" not in json.dumps(context)
    try:
        with (
            patch(VERIFY, return_value=LogicalMessage.blank()) as verify,
            patch("custom_components.vestahome.async_setup_entry", return_value=True),
        ):
            result = await hass.config_entries.flow.async_init(
                "vestahome", context=context, data=None
            )
            await hass.async_block_till_done()
    finally:
        release_flow(permit)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    binding.assert_awaited_once()
    entry = result["result"]
    assert entry.data["api_key"] == "synthetic-source-key"
    assert "synthetic-source-key" not in repr(dict(entry.options))
    assert entry.options[PENDING] is True
    assert entry.options[OPTION][0]["operation"] == operation
    assert take_flow(hass, permit) is None
    verify.assert_awaited_once()
    with pytest.raises(ConfigEntryError, match="explicit recovery"):
        await actual_setup_entry(hass, entry)
    apply_initial_settings(hass, entry)
    device = device_registry.async_get(hass).async_get_device_by_identifier(
        ("vestahome", entry.entry_id), entry.entry_id
    )
    expected = area.id if with_room else None
    assert device is not None and device.area_id == expected
    native = NativeBoards(hass)
    assert (
        next(row for row in native.capture() if row.entry_id == entry.entry_id).area_id == expected
    )
    # Native creation/assignment is proved here; full loaded coordinator and
    # end-to-end actor-bound import acceptance remain distinct harness tests.
