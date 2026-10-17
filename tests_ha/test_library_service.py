"""Library worker ownership using the isolated HA host's real executor/loop."""

import asyncio
import threading
from unittest.mock import patch

import pytest

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_database import LibraryDatabase, LibraryStorageError
from custom_components.vestahome.library_repository import SqliteLibrary
from custom_components.vestahome.library_service import LibraryService


async def test_library_start_and_receipt_on_host_executor(hass, tmp_path):
    path = tmp_path / "library.sqlite3"
    await hass.async_add_executor_job(LibraryDatabase(path).create)
    service = LibraryService(SqliteLibrary(path), hass.async_add_executor_job)
    try:
        await service.async_start()
        message = LogicalMessage.blank()
        args = ("create", "Synthetic candle", SAVED_CATEGORY_ID, message)
        token = await service.async_prepare(*args)
        result = await service.async_execute(token, *args)
        assert await service.async_reconcile(token) == result
        assert (await service.async_get(result.references[0][0])).message == message
    finally:
        await service.async_close()
    assert service.state == "closed"


async def test_library_cancelled_caller_and_close_timeout_keep_real_worker(hass, tmp_path):
    path = tmp_path / "library.sqlite3"
    await hass.async_add_executor_job(LibraryDatabase(path).create)
    repository = SqliteLibrary(path)
    service = LibraryService(repository, hass.async_add_executor_job)
    await service.async_start()
    args = ("create", "Synthetic candle", SAVED_CATEGORY_ID, LogicalMessage.blank())
    token = await service.async_prepare(*args)
    entered, release = threading.Event(), threading.Event()

    def before_commit(_connection):
        entered.set()
        if not release.wait(5):
            raise RuntimeError("synthetic release timeout")

    with patch.object(repository, "_before_commit", side_effect=before_commit):
        task = asyncio.create_task(service.async_execute(token, *args))
        try:
            async with asyncio.timeout(2):
                while not entered.is_set():
                    await asyncio.sleep(0.001)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            with pytest.raises(LibraryStorageError, match="library_shutdown_incomplete"):
                await service.async_close(timeout=0.01)
            assert service.state == "closing"
            with pytest.raises(LibraryStorageError, match="library_closed"):
                await service.async_page_items()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
            await service.async_close()
    assert service.state == "closed"
    result = await hass.async_add_executor_job(repository.reconcile, token)
    assert result.generation == 1
