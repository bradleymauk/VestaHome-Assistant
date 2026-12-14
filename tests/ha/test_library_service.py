"""Real HA executor ownership around a committed schema-17 Library receipt."""

import asyncio
import threading
from unittest.mock import patch

import pytest

from custom_components.vestahome.library_database import LibraryStorageError
from custom_components.vestahome.library_host import async_setup_library
from tests import current_library_worker as current


async def test_library_cancelled_caller_and_close_timeout_keep_real_worker(hass):
    owner = await async_setup_library(hass)
    repository = owner.connected_library.repository
    service = owner.service
    prepared = await current.prepare_board(owner)
    entered, release = threading.Event(), threading.Event()

    def after_commit():
        entered.set()
        if not release.wait(5):
            raise RuntimeError("synthetic release timeout")

    with patch.object(repository, "_after_commit", side_effect=after_commit):
        task = asyncio.create_task(current.request(owner, "execute", **prepared))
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
                await service.async_storage_diagnostics()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
            await service.async_close()
    assert service.state == "closed"

    from custom_components.vestahome.library_wire import token

    def lookup():
        authority = owner.connected_library.authority
        return repository.reconcile(authority.capture(current.ACTOR), token(prepared["token"]))

    result = await hass.async_add_executor_job(lookup)
    assert result.generation == 1
