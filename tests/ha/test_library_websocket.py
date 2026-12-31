"""Actual HA dispatch and SQL worker with synthetic auth; never live access."""

import asyncio
import json
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.vestahome import async_setup
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.library_websocket import COMMAND
from tests.ha.ws_helpers import connection


async def call(hass, client, responses, *, action="request", payload=None, **outer):
    responses.clear()
    responses.received.clear()
    msg = {"id": client.last_id + 1, "type": COMMAND, "action": action, **outer}
    if payload is not None:
        msg["payload"] = json.dumps(payload) if type(payload) is dict else payload
    client.async_handle(msg)
    await asyncio.wait_for(responses.received.wait(), 3)
    await hass.async_block_till_done()
    assert len(responses) == 1
    return responses[0]


def decoded(reply):
    assert reply["success"], reply
    return json.loads(reply["result"]["payload"])["result"]


async def request(hass, client, responses, op, **values):
    return decoded(await call(hass, client, responses, payload=dict(version=2, op=op, **values)))


async def prepare_creation(hass, client, responses):
    policy = await request(hass, client, responses, "policy")
    exact = creation() | dict(collection=policy["collection"], generation=policy["generation"])
    prepared = await request(hass, client, responses, "prepare", **exact)
    return exact | dict(token=prepared["token"], confirmed=prepared["confirmation_required"])


async def test_browser_admission_denial_is_not_reported_as_storage_failure(hass, library):
    client, responses = connection(hass)
    assert library.connected_library is not None
    with patch(
        "custom_components.vestahome.connected_library_browser.request",
        new=AsyncMock(side_effect=LibraryError("unauthorized")),
    ) as denied:
        reply = await call(hass, client, responses, payload={"version": 2, "op": "policy"})
    denied.assert_awaited_once()
    assert reply["success"] is False
    assert reply["error"]["code"] == "unauthorized"


def creation(name="Synthetic private candle"):
    return {
        "command": "create",
        "arguments": {
            "name": name,
            "category_id": SAVED_CATEGORY_ID,
            "message": json.loads(LogicalMessage.blank().to_json()),
        },
    }


@pytest.fixture
async def library(hass):
    assert await async_setup(hass, {})
    await hass.async_block_till_done()
    yield hass.data[DATA_KEY]
    await hass.data[DATA_KEY].service.async_close()


async def test_fresh_catalog_status_and_original_review_use_registered_admin_boundary(hass):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    try:
        client, responses = connection(hass)
        status = await call(hass, client, responses, action="status")
        assert status["result"] == {
            "state": "ready",
            "error": None,
            "catalog": True,
            "connected": True,
            "shared_execution": False,
        }
        assert (await call(hass, client, responses, action="retry"))["result"] == status["result"]

        page = await request(hass, client, responses, "items", limit=32)
        assert [row["name"] for row in page["entries"]] == ["Color field"]
        assert page["entries"][0]["is_original"]
        protected = await call(
            hass,
            client,
            responses,
            payload={"version": 2, "op": "find_original", "name": "Color Field"},
        )
        # The built-in asset fails Overwrite admission before name validation.
        assert protected["error"]["code"] == "connected_unauthorized"
        denied, replies = connection(hass, admin=False)
        assert (await call(hass, denied, replies, action="status"))["error"][
            "code"
        ] == "unauthorized"
    finally:
        await owner.service.async_close()


async def test_registered_once_admin_read_write_without_any_board(hass, library):
    registered = hass.data["websocket_api"][COMMAND]
    assert await async_setup(hass, {})
    assert hass.data["websocket_api"][COMMAND] == registered
    client, responses = connection(hass)
    assert not hass.config_entries.async_entries("vestahome")
    with (
        patch("custom_components.vestahome.coordinator.async_verify_connection") as read,
        patch("custom_components.vestahome.coordinator.async_publish_message") as send,
    ):
        status = await call(hass, client, responses, action="status")
        assert status["result"]["connected"] is True
        original = await prepare_creation(hass, client, responses)
        token = original["token"]
        assert await request(hass, client, responses, "reconcile", token=token) is None
        result = await request(hass, client, responses, "execute", **original)
        assert "Synthetic private candle" not in str(result)
        assert await request(hass, client, responses, "execute", **original) == result
        identity, revision = result["references"][0]
        item = await request(
            hass, client, responses, "get", identity=identity, expected_revision=revision
        )
        assert item["name"] == "Synthetic private candle"
        assert item["revision"] == "1"
        read.assert_not_called()
        send.assert_not_called()


@pytest.mark.parametrize("action", ["status", "retry", "request"])
async def test_non_admin_cannot_read_retry_reserve_or_write(hass, library, action):
    client, responses = connection(hass, admin=False)
    with patch.object(library.connected_library, "request") as connected:
        reply = await call(
            hass,
            client,
            responses,
            action=action,
            payload={"version": 2, "op": "policy"} if action == "request" else None,
        )
        assert reply["error"]["code"] == "unauthorized"
        connected.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [None, False, [], "private-invalid-body", '{"op":"get","op":"page_items"}', "x" * 262145],
)
async def test_bad_payload_uses_safe_errors_and_does_not_disable_library(
    hass, library, payload, caplog
):
    client, responses = connection(hass)
    reply = await call(hass, client, responses, payload=payload)
    assert reply["error"]["code"] == "invalid_library_request"
    assert "private-invalid-body" not in str(reply) + caplog.text
    assert library.service.state == "ready"
    assert (await request(hass, client, responses, "items", users_only=True))["entries"] == []


async def test_outer_fields_do_not_enter_ha_schema_error_interpolation(hass, library, caplog):
    client, responses = connection(hass)
    reply = await call(
        hass,
        client,
        responses,
        payload={"version": 2, "op": "items"},
        private_unknown="private-unknown-value",
    )
    assert reply["error"]["code"] == "invalid_library_request"
    assert "private-unknown-value" not in str(reply) + caplog.text
    client.logger.exception.assert_not_called()


async def test_lost_commit_reply_retries_admission_and_reconciles_original_only(
    hass, library, caplog
):
    client, responses = connection(hass)
    original = await prepare_creation(hass, client, responses)
    token = original["token"]
    repository = await hass.async_add_executor_job(lambda: library.service._repository.repository)
    with patch.object(
        repository,
        "_after_commit",
        side_effect=RuntimeError("private database path and content"),
    ):
        reply = await call(
            hass, client, responses, payload={"version": 2, "op": "execute", **original}
        )
    assert reply["error"]["code"] == "library_unavailable"
    assert "private database path and content" not in str(reply) + caplog.text
    assert library.service.state == "failed"
    assert (await call(hass, client, responses, action="retry"))["result"]["state"] == "ready"
    recovered = await request(hass, client, responses, "reconcile", token=token)
    assert recovered["references"]
    assert await request(hass, client, responses, "execute", **original) == recovered
    page = await request(hass, client, responses, "items", users_only=True)
    assert len(page["entries"]) == 1


@pytest.mark.parametrize("change", ["disconnect", "revoke", "replace_owner"])
async def test_inflight_commit_is_owned_but_private_reply_is_fenced(hass, library, change):
    client, responses = connection(hass)
    original = await prepare_creation(hass, client, responses)
    token = original["token"]
    entered, release = threading.Event(), threading.Event()

    def held():
        entered.set()
        if not release.wait(5):
            raise RuntimeError("synthetic release timeout")

    responses.clear()
    responses.received.clear()
    repository = await hass.async_add_executor_job(lambda: library.service._repository.repository)
    with patch.object(repository, "_after_commit", new=held):
        client.async_handle(
            {
                "id": client.last_id + 1,
                "type": COMMAND,
                "action": "request",
                "payload": json.dumps({"version": 2, "op": "execute", **original}),
            }
        )
        try:
            async with asyncio.timeout(2):
                while not entered.is_set():
                    await asyncio.sleep(0.001)
            other, other_responses = connection(hass)
            other.async_handle(
                {
                    "id": 1,
                    "type": COMMAND,
                    "action": "request",
                    "payload": '{"version":2,"op":"items"}',
                }
            )
            async with asyncio.timeout(2):
                while not library.service._work.pending:
                    await asyncio.sleep(0.001)
            assert not other_responses
            if change == "disconnect":
                client.async_handle_close()
            elif change == "revoke":
                client.user = SimpleNamespace(is_admin=False)
            else:
                hass.data[DATA_KEY] = object()
        finally:
            release.set()
            # HA excludes WebSocket background responders from its default idle
            # wait. Wait for both owners, not merely unrelated foreground tasks.
            async with asyncio.timeout(3):
                while (
                    library.service._worker is not None
                    or "vestahome_library_request" in client.subscriptions
                ):
                    await asyncio.sleep(0.001)
            await hass.async_block_till_done()
            hass.data[DATA_KEY] = library
    await asyncio.wait_for(other_responses.received.wait(), 2)
    if change == "replace_owner":
        assert other_responses[0]["error"]["code"] == "library_closed"
    else:
        assert other_responses[0]["success"]
    if change == "disconnect":
        assert not responses
        client.logger.debug.assert_not_called()
    else:
        assert responses[0]["error"]["code"] == (
            "unauthorized" if change == "revoke" else "library_closed"
        )
        assert "Synthetic private candle" not in str(responses)
    assert "vestahome_library_request" not in client.subscriptions
    other, other_responses = connection(hass)
    receipt = await request(hass, other, other_responses, "reconcile", token=token)
    assert receipt["references"]


async def test_failed_admission_retry_preserves_existing_invalid_store(hass, caplog):
    directory = Path(hass.config.path("vestahome"))
    directory.mkdir()
    path = directory / "library.sqlite3"
    path.write_bytes(b"private existing invalid database")
    assert await async_setup(hass, {})
    client, responses = connection(hass)
    reply = await call(hass, client, responses, action="retry")
    assert reply["result"]["state"] == "failed"
    assert reply["result"]["connected"] is True
    assert path.read_bytes() == b"private existing invalid database"
    assert "private existing invalid database" not in caplog.text + str(reply)
    await hass.data[DATA_KEY].service.async_close()
