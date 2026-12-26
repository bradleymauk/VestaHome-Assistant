"""Real isolated HA startup/stop ownership without board entries or live data."""

import asyncio
import json
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STOP

from custom_components.vestahome import async_setup, async_unload_entry
from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.frontend_targets import shared_execution_required
from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import DATA_KEY, async_setup_library


async def connected(owner, op, **values):
    """Trusted test adapter supplies a controller, never a browser actor field."""
    actor = ServerActor(None, "synthetic_admin", "synthetic_browser", True)
    return json.loads(
        await owner.connected_library.request(
            actor, json.dumps({"version": 2, "op": op, **values}), lambda: None
        )
    )["result"]


async def create(owner):
    policy = await connected(owner, "policy")
    descriptor = {
        "collection": policy["collection"],
        "generation": policy["generation"],
        "command": "create",
        "arguments": {
            "name": "Synthetic candle",
            "category_id": SAVED_CATEGORY_ID,
            "message": json.loads(LogicalMessage.blank().to_json()),
        },
    }
    prepared = await connected(owner, "prepare", **descriptor)
    result = await connected(
        owner, "execute", token=prepared["token"], confirmed=False, **descriptor
    )
    return prepared["token"], result


async def test_domain_setup_owns_one_library_and_normal_stop_closes_admission(hass):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    assert owner.service.state == "ready"
    assert owner.service.catalog_supported
    page = await connected(owner, "items")
    assert [(row["name"], row["is_original"]) for row in page["entries"]] == [("Color field", True)]
    assert owner.error is None
    token, result = await create(owner)
    assert await async_setup(hass, {})
    assert hass.data[DATA_KEY] is owner
    assert await connected(owner, "reconcile", token=token) == result
    assert not hass.config_entries.async_entries("vestahome")
    hass.bus.async_fire_internal(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert owner.service.state == "closed"
    with pytest.raises(LibraryStorageError, match="library_closed"):
        await owner.service.async_storage_diagnostics()
    assert hass.data[DATA_KEY] is owner


async def test_existing_empty_directory_fails_closed_without_disabling_setup(hass):
    directory = Path(hass.config.path("vestahome"))
    await hass.async_add_executor_job(directory.mkdir)
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    assert owner.service.state == "failed"
    assert owner.error == "library_store_missing"
    await owner.async_start()
    assert owner.error == "library_store_missing"
    assert not await hass.async_add_executor_job((directory / "library.sqlite3").exists)
    await owner.async_stop(None)


async def test_fresh_catalog_execution_is_native_until_roles_are_provisioned(hass):
    assert await async_setup(hass, {})
    owner = hass.data[DATA_KEY]
    assert owner.connected_library is not None
    assert owner.native_execution_unprovisioned
    roles = owner.connected_library.authority.store
    assert roles.snapshot["revision"] == 1
    assert not shared_execution_required(owner)
    await owner.connected_library._call(
        lambda: roles.change(
            1, lambda value: value["groups"].update({str(uuid4()): "Admin"}), lambda: None
        )
    )
    assert shared_execution_required(owner)


async def test_installed_startup_rejects_retired_connected_storage(hass):
    import sqlite3
    from contextlib import closing
    from pathlib import Path

    from custom_components.vestahome.library_installation import InstallationRepository

    database = Path(hass.config.path("vestahome", "library.sqlite3"))
    previous = InstallationRepository.for_catalog_fixture(database)
    await hass.async_add_executor_job(previous.validate_startup)

    def retire_header():
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("PRAGMA user_version=7")

    await hass.async_add_executor_job(retire_header)
    before = await hass.async_add_executor_job(database.read_bytes)
    owner = await async_setup_library(hass)
    assert owner.service.state == "failed"
    assert owner.error == "unsupported_library_schema"
    assert owner.connected_library is None
    assert await hass.async_add_executor_job(database.read_bytes) == before
    await owner.async_stop(None)


async def test_board_entry_removal_does_not_close_or_delete_domain_library(hass):
    owner = await async_setup_library(hass)
    token, result = await create(owner)
    coordinator = SimpleNamespace(async_shutdown=AsyncMock())
    entry = SimpleNamespace(runtime_data=coordinator, data={})
    with patch.object(hass.config_entries, "async_unload_platforms", return_value=True):
        assert await async_unload_entry(hass, entry)
    coordinator.async_shutdown.assert_awaited_once()
    assert entry.runtime_data is None
    assert owner.service.state == "ready"
    assert await connected(owner, "reconcile", token=token) == result
    await owner.async_stop(None)


async def test_setup_cancellation_retains_one_worker_and_stop_drains_it(hass):
    entered, release = threading.Event(), threading.Event()
    from custom_components.vestahome.library_installation import InstallationRepository

    original = InstallationRepository.validate_startup

    def held(repository):
        entered.set()
        if not release.wait(5):
            raise RuntimeError("synthetic release timeout")
        return original(repository)

    with patch.object(InstallationRepository, "validate_startup", held):
        task = asyncio.create_task(async_setup_library(hass))
        try:
            async with asyncio.timeout(2):
                while not entered.is_set():
                    await asyncio.sleep(0.001)
            owner = hass.data[DATA_KEY]
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert await async_setup_library(hass) is owner
            stopping = asyncio.create_task(owner.async_stop(None))
            await asyncio.sleep(0)
            assert owner.service.state == "closing"
            assert not stopping.done()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
            await owner.async_stop(None)
            if "stopping" in locals():
                await stopping
    assert owner.service.state == "closed"


async def test_disconnected_request_retains_worker_until_owned_shutdown_drain(hass):
    """A lost read caller cannot cancel its SQL worker or release the domain owner."""
    owner = await async_setup_library(hass)
    entered, release = threading.Event(), threading.Event()
    repository = owner.connected_library.repository
    original = repository.query

    def held(*args, **kwargs):
        entered.set()
        if not release.wait(5):
            raise RuntimeError("synthetic release timeout")
        return original(*args, **kwargs)

    with patch.object(repository, "query", held):
        request = asyncio.create_task(connected(owner, "items"))
        stopping = None
        try:
            async with asyncio.timeout(2):
                while not entered.is_set():
                    await asyncio.sleep(0.001)
            worker = owner.service._worker
            request.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request
            stopping = asyncio.create_task(owner.async_stop(None))
            await asyncio.sleep(0)
            assert owner.service._worker is worker and not worker.cancelled()
            assert owner.service.state == "closing"
            assert hass.data[DATA_KEY] is owner and not stopping.done()
        finally:
            release.set()
            await asyncio.gather(request, return_exceptions=True)
            await owner.async_stop(None)
            if stopping is not None:
                await stopping
    assert owner.service.state == "closed"
    assert owner.error is None


async def test_stop_timeout_retains_owner_and_later_worker_completion_closes(hass, caplog):
    owner = await async_setup_library(hass)
    entered, release = threading.Event(), threading.Event()
    loop_thread = threading.get_ident()

    def held(*_args):
        assert threading.get_ident() != loop_thread
        entered.set()
        if not release.wait(5):
            raise RuntimeError("synthetic release timeout")

    with patch("custom_components.vestahome.diagnostic_storage.snapshot", new=held):
        task = asyncio.create_task(owner.service.async_storage_diagnostics())
        try:
            async with asyncio.timeout(2):
                while not entered.is_set():
                    await asyncio.sleep(0.001)
            with patch("custom_components.vestahome.library_host.SHUTDOWN_SECONDS", 0.01):
                await owner.async_stop(None)
            assert owner.error == "library_shutdown_incomplete"
            assert owner.service.state == "closing"
            assert hass.data[DATA_KEY] is owner
            assert "pending ownership retained" in caplog.text
        finally:
            release.set()
            await task
            await owner.async_stop(None)
    assert owner.service.state == "closed"
