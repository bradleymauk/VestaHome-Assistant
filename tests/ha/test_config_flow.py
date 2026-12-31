"""Actual HA flow manager with synthetic validators and isolated config storage."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.errors import (
    BoardTypeMismatch,
    CannotConnect,
    InvalidAuth,
    LocalApiError,
)

DOMAIN = "vestahome"
DATA = {
    "origin": "http://synthetic.invalid:7000",
    "api_key": "synthetic-private-key",
    "board_id": "synthetic_board_id",
}
VERIFY = "custom_components.vestahome.config_flow.async_verify_connection"


async def begin_board(hass, data=None, *, product="Flagship"):
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert menu["type"] is FlowResultType.MENU
    assert menu["menu_options"] == ["playground", "board", "note", "import_configuration"]
    result = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "note" if product == "Note" else "board"}
    )
    if data is not None:
        return await hass.config_entries.flow.async_configure(result["flow_id"], data)
    return result


@pytest.mark.parametrize("product", ["Flagship", "Note"])
async def test_initial_form_has_password_selector_and_no_verification(hass, product):
    with patch(VERIFY) as verify:
        result = await begin_board(hass, product=product)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "board"
    assert result["errors"] == {}
    assert "synthetic-private-key" not in repr(result)
    schema = result["data_schema"].schema
    assert schema["api_key"].config["type"] == "password"
    assert result["description_placeholders"]["configuration_product"] == product
    assert ("special_bit" in schema) is (product == "Flagship")
    verify.assert_not_called()


async def test_verified_entry_saves_normalized_address_only_after_success(hass):
    with (
        patch(VERIFY, return_value=LogicalMessage.blank()) as verify,
        patch("custom_components.vestahome.async_setup_entry", return_value=True),
    ):
        result = await begin_board(hass, DATA | {"origin": " HTTP://SYNTHETIC.invalid:7000/ "})
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA
    assert result["result"].unique_id == DATA["board_id"]
    assert verify.await_args.args[1].origin == DATA["origin"]


@pytest.mark.parametrize("product, height, width", [("Flagship", 6, 22), ("Note", 3, 15)])
async def test_flow_through_real_validator_transport_and_decoder_with_fake_http(
    hass, product, height, width
):
    async def stream(size):
        yield json.dumps([[0] * width for _ in range(height)]).encode()

    response = MagicMock(status=200, headers={})
    response.content.iter_chunked.side_effect = stream
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=response)
    context.__aexit__ = AsyncMock(return_value=False)
    session = MagicMock()
    session.get.return_value = context
    with (
        patch(
            "custom_components.vestahome.connection.async_create_clientsession",
            return_value=session,
        ),
        patch("custom_components.vestahome.async_setup_entry", return_value=True),
    ):
        result = await begin_board(hass, DATA, product=product)
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    expected = DATA | ({"product": "Note"} if product == "Note" else {})
    assert result["data"] == expected
    assert result["result"].title == f"Vestaboard {product}"
    assert result["result"].unique_id == DATA["board_id"]
    assert result["result"].options["special_bit"] == "Heart"
    session.get.assert_called_once()
    session.post.assert_not_called()
    session.detach.assert_called_once()
    context.__aexit__.assert_awaited_once()


async def test_native_note_wrong_frame_keeps_note_selected_until_verified(hass):
    frame = [[0] * 22 for _ in range(6)]

    async def stream(size):
        yield json.dumps(frame).encode()

    response = MagicMock(status=200, headers={})
    response.content.iter_chunked.side_effect = stream
    context = MagicMock(__aenter__=AsyncMock(return_value=response))
    session = MagicMock()
    session.get.return_value = context
    with (
        patch(
            "custom_components.vestahome.connection.async_create_clientsession",
            return_value=session,
        ),
        patch("custom_components.vestahome.async_setup_entry", return_value=True),
    ):
        refused = await begin_board(hass, DATA, product="Note")
        assert refused["errors"] == {"base": "board_type_mismatch"}
        assert refused["description_placeholders"]["configuration_product"] == "Note"
        assert DATA["api_key"] not in repr(refused)
        assert hass.config_entries.async_entries(DOMAIN) == []
        frame = [[0] * 15 for _ in range(3)]
        created = await hass.config_entries.flow.async_configure(refused["flow_id"], DATA)
        await hass.async_block_till_done()
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert created["data"]["product"] == "Note"
    assert session.get.call_count == 2
    session.post.assert_not_called()


@pytest.mark.parametrize(
    "error, code",
    [
        (InvalidAuth(), "invalid_auth"),
        (CannotConnect(), "cannot_connect"),
        (LocalApiError(), "invalid_response"),
        (BoardTypeMismatch(), "board_type_mismatch"),
    ],
)
async def test_verification_failure_stays_in_form_and_saves_nothing(hass, error, code):
    with patch(VERIFY, side_effect=error):
        result = await begin_board(hass, DATA)
    assert result["errors"] == {"base": code}
    assert hass.config_entries.async_entries(DOMAIN) == []
    assert DATA["api_key"] not in repr(result)


@pytest.mark.parametrize(
    "updates, errors",
    [
        ({"origin": "https://unsafe.invalid"}, {"origin": "invalid_origin"}),
        ({"api_key": "bad\nkey"}, {"api_key": "invalid_key"}),
    ],
)
async def test_invalid_input_never_verifies_or_saves(hass, updates, errors):
    with patch(VERIFY) as verify:
        result = await begin_board(hass, DATA | updates)
    assert result["errors"] == errors
    verify.assert_not_called()
    assert hass.config_entries.async_entries(DOMAIN) == []


@pytest.mark.parametrize("product", ["Flagship", "Note"])
async def test_existing_endpoint_aborts_before_verification(hass, product):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA)
    entry.add_to_hass(hass)
    with patch(VERIFY) as verify:
        result = await begin_board(hass, DATA, product=product)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    verify.assert_not_called()


@pytest.mark.parametrize("product", ["Flagship", "Note"])
async def test_concurrent_saved_endpoint_is_rechecked_after_verification(hass, product):
    async def verify(*args, **kwargs):
        MockConfigEntry(domain=DOMAIN, data=DATA).add_to_hass(hass)
        return LogicalMessage.blank()

    with patch(VERIFY, side_effect=verify):
        result = await begin_board(hass, DATA, product=product)
    assert result["type"] is FlowResultType.ABORT
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_cancelled_verification_never_creates_an_entry(hass):
    with patch(VERIFY, side_effect=asyncio.CancelledError()):
        with pytest.raises(asyncio.CancelledError):
            await begin_board(hass, DATA)
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_failed_attempt_can_retry_without_enablement(hass):
    with (
        patch(VERIFY, side_effect=[CannotConnect(), LogicalMessage.blank()]) as verify,
        patch("custom_components.vestahome.async_setup_entry", return_value=True),
    ):
        result = await begin_board(hass, DATA)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert verify.await_count == 2


async def test_full_setup_creates_one_verified_named_entry_with_initial_preferences(hass):
    area = area_registry.async_get(hass).async_create("Synthetic Studio")
    with (
        patch(VERIFY, return_value=LogicalMessage.blank()) as verify,
        patch("custom_components.vestahome.async_setup_entry", return_value=True),
    ):
        result = await begin_board(
            hass,
            DATA | {"name": "Studio", "appearance": "White", "area_id": area.id, "polling": False},
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].title == "Studio"
    assert result["data"] == DATA
    assert result["result"].options == {
        "setup_appearance": "White",
        "initial_area_id": area.id,
        "initial_polling": False,
        "special_bit": "Heart",
        "subscribe_to_updates": True,
    }
    verify.assert_awaited_once()


async def test_activation_retries_verification_without_repeating_enablement(hass):
    from custom_components.vestahome.domain.configuration import ConnectionDraft

    with (
        patch(
            "custom_components.vestahome.board_setup_flow.async_activate",
            return_value=ConnectionDraft(DATA["origin"], "new-synthetic-key"),
        ) as activate,
        patch(VERIFY, side_effect=[CannotConnect(), LogicalMessage.blank()]) as verify,
        patch("custom_components.vestahome.async_setup_entry", return_value=True),
    ):
        result = await begin_board(
            hass,
            {
                "origin": DATA["origin"],
                "board_id": DATA["board_id"],
                "name": "Studio",
                "enablement_token": "synthetic-token",
            },
        )
        assert result["step_id"] == "activated"
        assert result["description_placeholders"]["generated_key"] == "new-synthetic-key"
        assert not hass.config_entries.async_entries(DOMAIN)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"action": "verify"}
        )
        assert result["errors"] == {"base": "cannot_connect"}
        assert result["description_placeholders"]["generated_key"] == "new-synthetic-key"
        assert not hass.config_entries.async_entries(DOMAIN)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"action": "verify"}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["api_key"] == "new-synthetic-key"
    assert "enablement_token" not in result["data"]
    activate.assert_awaited_once()
    assert verify.await_count == 2
