"""Actual HA editing/reauth flows with synthetic verification and reload checks."""

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_RECONFIGURE
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.errors import CannotConnect, InvalidAuth

DOMAIN = "vestahome"
DATA = {"origin": "http://synthetic.invalid:7000", "api_key": "synthetic-original-key"}
UPDATED = {"origin": "http://second.invalid:7000", "api_key": "synthetic-new-key"}
VERIFY = "custom_components.vestahome.config_flow.async_verify_connection"


@pytest.fixture
def entry(hass):
    entry = MockConfigEntry(domain=DOMAIN, title="My board", data=DATA)
    entry.add_to_hass(hass)
    return entry


async def begin(hass, entry, source):
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": source, "entry_id": entry.entry_id},
        data=dict(entry.data) if source == SOURCE_REAUTH else None,
    )


@pytest.mark.parametrize(
    "source,step", [(SOURCE_RECONFIGURE, "reconfigure"), (SOURCE_REAUTH, "reauth_confirm")]
)
async def test_edit_form_never_exposes_saved_key_or_verifies_without_submission(
    hass, entry, source, step
):
    with patch(VERIFY) as verify:
        result = await begin(hass, entry, source)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == step
    assert DATA["api_key"] not in repr(result)
    assert result["data_schema"].schema["api_key"].config["type"] == "password"
    verify.assert_not_called()


@pytest.mark.parametrize("source", [SOURCE_RECONFIGURE, SOURCE_REAUTH])
async def test_verified_update_preserves_entry_identity_and_schedules_one_reload(
    hass, entry, source
):
    result = await begin(hass, entry, source)
    submitted = UPDATED if source == SOURCE_RECONFIGURE else {"api_key": UPDATED["api_key"]}
    with (
        patch(VERIFY, return_value=LogicalMessage.blank()),
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], submitted)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == (
        "reconfigure_successful" if source == SOURCE_RECONFIGURE else "reauth_successful"
    )
    assert dict(entry.data) == (
        UPDATED if source == SOURCE_RECONFIGURE else DATA | {"api_key": UPDATED["api_key"]}
    )
    assert entry.title == "My board"
    assert hass.config_entries.async_entries(DOMAIN) == [entry]
    assert entry.unique_id is None
    reload.assert_called_once_with(entry.entry_id)


@pytest.mark.parametrize("key_data", [{}, {"api_key": ""}])
async def test_optional_blank_key_retains_saved_key_and_verifies_new_origin(hass, entry, key_data):
    result = await begin(hass, entry, SOURCE_RECONFIGURE)
    with (
        patch(VERIFY, return_value=LogicalMessage.blank()) as verify,
        patch.object(hass.config_entries, "async_schedule_reload"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"origin": UPDATED["origin"]} | key_data
        )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["api_key"] == DATA["api_key"]
    assert verify.await_args.args[1].origin == UPDATED["origin"]
    assert verify.await_args.args[1].api_key == DATA["api_key"]


@pytest.mark.parametrize("source", [SOURCE_RECONFIGURE, SOURCE_REAUTH])
@pytest.mark.parametrize("failure", [CannotConnect(), InvalidAuth()])
async def test_failed_verification_does_not_save_or_reload_or_echo_replacement(
    hass, entry, source, failure
):
    result = await begin(hass, entry, source)
    submitted = UPDATED if source == SOURCE_RECONFIGURE else {"api_key": UPDATED["api_key"]}
    with (
        patch(VERIFY, side_effect=failure),
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], submitted)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": failure.code}
    assert dict(entry.data) == DATA
    assert UPDATED["api_key"] not in repr(result)
    assert DATA["api_key"] not in repr(result)
    reload.assert_not_called()


async def test_duplicate_endpoint_rejected_before_io_and_preserves_both_entries(hass, entry):
    other = MockConfigEntry(domain=DOMAIN, data=UPDATED)
    other.add_to_hass(hass)
    result = await begin(hass, entry, SOURCE_RECONFIGURE)
    with patch(VERIFY) as verify:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], UPDATED)
    assert result["reason"] == "already_configured"
    assert dict(entry.data) == DATA
    assert dict(other.data) == UPDATED
    verify.assert_not_called()


@pytest.mark.parametrize("product", ["Flagship", "Note"])
@pytest.mark.parametrize("source", [SOURCE_RECONFIGURE, SOURCE_REAUTH])
async def test_duplicate_created_during_validation_is_rechecked(hass, entry, product, source):
    original = DATA | {"product": product, "board_id": "synthetic-hardware"}
    hass.config_entries.async_update_entry(entry, data=original)
    result = await begin(hass, entry, source)
    endpoint = UPDATED["origin"] if source == SOURCE_RECONFIGURE else DATA["origin"]
    submitted = UPDATED if source == SOURCE_RECONFIGURE else {"api_key": UPDATED["api_key"]}

    async def verify(*_args, **kwargs):
        assert kwargs == ({"product": "Note"} if product == "Note" else {})
        competing = original | {"origin": endpoint, "api_key": "synthetic-competitor"}
        MockConfigEntry(domain=DOMAIN, data=competing).add_to_hass(hass)
        return NoteMessage.blank() if product == "Note" else LogicalMessage.blank()

    with (
        patch(VERIFY, side_effect=verify) as read,
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], submitted)
    assert result["reason"] == "already_configured"
    assert dict(entry.data) == original
    assert len(hass.config_entries.async_entries(DOMAIN)) == 2
    read.assert_awaited_once()
    reload.assert_not_called()


async def test_concurrent_edit_cannot_overwrite_newer_saved_values(hass, entry):
    result = await begin(hass, entry, SOURCE_RECONFIGURE)
    newer = DATA | {"api_key": "synthetic-newer-key"}

    async def verify(*args):
        hass.config_entries.async_update_entry(entry, data=newer)
        return LogicalMessage.blank()

    with (
        patch(VERIFY, side_effect=verify),
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], UPDATED)
    assert result["reason"] == "configuration_changed"
    assert dict(entry.data) == newer
    reload.assert_not_called()


async def test_change_while_form_is_open_aborts_before_verification(hass, entry):
    result = await begin(hass, entry, SOURCE_RECONFIGURE)
    newer = DATA | {"api_key": "synthetic-newer-key"}
    hass.config_entries.async_update_entry(entry, data=newer)
    with patch(VERIFY) as verify:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], UPDATED)
    assert result["reason"] == "configuration_changed"
    assert dict(entry.data) == newer
    verify.assert_not_called()


async def test_caller_cancellation_preserves_saved_connection(hass, entry):
    result = await begin(hass, entry, SOURCE_RECONFIGURE)
    started = asyncio.Event()

    async def verify(*args):
        started.set()
        await asyncio.Event().wait()

    with (
        patch(VERIFY, side_effect=verify),
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
    ):
        task = asyncio.create_task(
            hass.config_entries.flow.async_configure(result["flow_id"], UPDATED)
        )
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert dict(entry.data) == DATA
    reload.assert_not_called()


@pytest.mark.parametrize("failure", [None, InvalidAuth])
async def test_aborted_form_cannot_settle_a_late_verification(hass, entry, failure):
    result = await begin(hass, entry, SOURCE_RECONFIGURE)
    started, finish = asyncio.Event(), asyncio.Event()

    async def verify(*args):
        started.set()
        await finish.wait()
        if failure is not None:
            raise failure()
        return LogicalMessage.blank()

    with (
        patch(VERIFY, side_effect=verify),
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
    ):
        task = asyncio.create_task(
            hass.config_entries.flow.async_configure(result["flow_id"], UPDATED)
        )
        await started.wait()
        hass.config_entries.flow.async_abort(result["flow_id"])
        finish.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert dict(entry.data) == DATA
    reload.assert_not_called()


@pytest.mark.parametrize(
    "source, submitted, errors",
    [
        (SOURCE_REAUTH, {"api_key": ""}, {"api_key": "invalid_key"}),
        (
            SOURCE_RECONFIGURE,
            {"origin": UPDATED["origin"], "api_key": " "},
            {"api_key": "invalid_key"},
        ),
        (
            SOURCE_RECONFIGURE,
            UPDATED | {"origin": "https://invalid.invalid"},
            {"origin": "invalid_origin"},
        ),
    ],
)
async def test_invalid_edits_never_verify_or_save(hass, entry, source, submitted, errors):
    result = await begin(hass, entry, source)
    with patch(VERIFY) as verify:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], submitted)
    assert result["errors"] == errors
    assert dict(entry.data) == DATA
    verify.assert_not_called()


async def test_successful_edit_reloads_real_entry_and_releases_old_coordinator(hass, entry):
    with patch(
        "custom_components.vestahome.coordinator.async_verify_connection",
        return_value=LogicalMessage.blank(),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
    previous = entry.runtime_data
    result = await begin(hass, entry, SOURCE_RECONFIGURE)
    with (
        patch(VERIFY, return_value=LogicalMessage.blank()),
        patch(
            "custom_components.vestahome.coordinator.async_verify_connection",
            return_value=LogicalMessage.blank(),
        ) as read,
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], UPDATED)
        await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.runtime_data is not previous
    assert read.await_args.args[1].origin == UPDATED["origin"]
    with patch("custom_components.vestahome.coordinator.async_verify_connection") as read:
        await previous.async_refresh()
        read.assert_not_called()
