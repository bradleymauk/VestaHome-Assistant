"""Native service/auth + actual authority, target gates and disposable SQL runs.

Only target discovery is synthetic. No runtime.start/provider dispatch is used
to seed test evidence; validated RotationRuns commands create the blank runs.
Linux execution remains separate from Windows foundation/source qualification.
"""

import asyncio
import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import pytest
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.core import Context
from homeassistant.exceptions import Unauthorized

from custom_components.vestahome import native_actions
from custom_components.vestahome.connected_rotation_host import ConnectedRotationHost
from custom_components.vestahome.const import DOMAIN
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.rotation_execution import RunRecord, RunStatus
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import (
    BoardRotation,
    RotationEntry,
    RotationTiming,
)
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.publication_author import assistant_group
from custom_components.vestahome.rotation_run_records import RotationRuns
from tests_ha.test_playground import playground as playground


@pytest.fixture
async def native_stop(hass, playground, monkeypatch):
    directory = Path(hass.config.config_dir).resolve()
    assert directory.is_relative_to(Path(__file__).resolve().parents[1] / "artifacts/ha-tests")
    library = hass.data[DATA_KEY]
    connected = library.connected_library
    assert connected is not None
    target = uuid4()
    board = playground.runtime_data
    binding = NS(available=(), native={})
    virtual = NS(identity=str(target), native=playground.entry_id)
    calls = []

    class TargetDiscovery:
        def __getattr__(self, name):
            return getattr(connected, name)

        async def request(self, actor, payload, check):
            check()
            op = json.loads(payload)["op"]
            calls.append(op)
            if op == "policy":
                result = json.loads(await connected.request(actor, payload, check))["result"]
            elif op == "targets":
                await connected._call(lambda: connected.authority.capture(actor).check(), read=True)
                result = json.dumps({"result": {"targets": [{"id": str(target)}]}})
            else:
                raise AssertionError("Stop must not prepare, publish, acknowledge or replay.")
            check()
            return result

    proxy = TargetDiscovery()
    host = ConnectedRotationHost(
        proxy, lambda entry_id: board if entry_id == playground.entry_id else None
    )
    # Blank sources are immutable and admitted by the domain. The seed callback
    # supplies data availability only; actual authority/transactions stay intact.
    store = RotationRuns(host.transaction, lambda _records, _run: {BLANK_SOURCE_ID})
    publish = AsyncMock(side_effect=AssertionError("Stop cannot send to a board."))
    notices = Mock(wraps=host.activity)
    host.runtime.publish, host.runtime.activity = publish, notices

    async def seed(kind):
        candidate = RunRecord(
            uuid4(),
            target,
            "synthetic_assistant",
            uuid4() if kind == "foreign" else assistant_group(library.service._startup_collection),
            "Synthetic stop qualification",
            BoardRotation(
                tuple(
                    RotationEntry(uuid4(), BLANK_SOURCE_ID, LogicalMessage.blank())
                    for _ in range(2)
                ),
                RotationTiming(5, 20),
            ),
            datetime(2030, 1, 1, tzinfo=UTC),
        )
        await host.call(store.admit, candidate)
        if kind == "uncertain":
            await host.call(store.claim, candidate.id, 0)
            await host.call(store.end, candidate.id, RunStatus.INTERRUPTED)
        elif kind == "terminal":
            await host.call(store.end, candidate.id, RunStatus.COMPLETED)
        else:
            assert kind in {"active", "foreign"}
        return await host.call(store.original, candidate.id)

    with monkeypatch.context() as changes:
        changes.setattr(library, "connected_library", proxy)
        changes.setattr(library, "connected_rotations", host)
        changes.setattr(library, "connected_schedules", NS(bindings=lambda: binding))
        changes.setattr(library, "assistant_playground", lambda: virtual, raising=False)
        await host.runtime.initialize()
        try:
            yield NS(
                library=library,
                host=host,
                store=store,
                target=target,
                seed=seed,
                publish=publish,
                notices=notices,
                calls=calls,
            )
        finally:
            await host.close()


async def stop(hass, playground, user):
    return await hass.services.async_call(
        DOMAIN,
        "stop_rotation",
        {"config_entry_id": playground.entry_id},
        blocking=True,
        return_response=True,
        context=Context(user_id=user.id),
    )


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("active", "stopped"),
        ("idle", "idle"),
        ("terminal", "idle"),
        ("uncertain", "uncertain"),
        ("foreign", "blocked"),
    ],
)
async def test_native_stop_retains_originals_and_never_publishes(
    hass, playground, native_stop, kind, expected
):
    state = native_stop
    original = None if kind == "idle" else await state.seed(kind)
    anchor = (original.id, 0) if original else None
    if kind in {"active", "uncertain", "foreign"}:
        state.host.runtime.clocks[state.target] = anchor
    admin = hass.data["vestahome_test_principals"][True][0]

    result = await stop(hass, playground, admin)

    assert result["outcome"] == expected and result["retry_safe"] is False
    assert UUID(result["operation_id"]).int
    state.publish.assert_not_awaited()
    assert state.calls == ["policy", "targets"]
    assert not state.library.service._gateway_fences
    assert not state.host.runtime.operations and not state.host.runtime.targets
    if original is None:
        assert await state.host.call(state.store.active, state.target) is None
    else:
        retained = await state.host.call(state.store.original, original.id)
        if kind == "active":
            assert retained.status == RunStatus.INTERRUPTED
            assert retained.revision == original.revision + 1
            assert state.target not in state.host.runtime.clocks
            state.notices.assert_called_once()
        else:
            assert retained == original
            state.notices.assert_not_called()
    if kind in {"uncertain", "foreign"}:
        assert state.host.runtime.clocks[state.target] == anchor
    if kind == "foreign":
        assert result["reason"] == "connected_unauthorized"


async def test_native_stop_viewer_is_refused_before_discovery(hass, playground, native_stop):
    viewer = hass.data["vestahome_test_principals"][False][0]
    with pytest.raises(Unauthorized):
        await stop(hass, playground, viewer)
    assert native_stop.calls == []
    native_stop.publish.assert_not_awaited()
    assert not native_stop.library.service._gateway_fences


async def test_native_stop_precommit_admin_demotion_rolls_back_sql(
    hass, playground, native_stop, monkeypatch
):
    state = native_stop
    original = await state.seed("active")
    anchor = (original.id, 0)
    state.host.runtime.clocks[state.target] = anchor
    admin = hass.data["vestahome_test_principals"][True][0]
    repository = state.host.connected.repository
    transaction = repository._transaction
    entered, release = asyncio.Event(), threading.Event()
    claims = []

    def guarded(operation, **kwargs):
        if kwargs.get("write"):
            commit = kwargs["before_commit"]

            def held():
                claims.append(True)
                hass.loop.call_soon_threadsafe(entered.set)
                if not release.wait(5):
                    raise AssertionError("Synthetic precommit release timed out.")
                commit()

            kwargs["before_commit"] = held
        return transaction(operation, **kwargs)

    with monkeypatch.context() as changes:
        changes.setattr(repository, "_transaction", guarded)
        task = hass.async_create_task(stop(hass, playground, admin))
        try:
            async with asyncio.timeout(5):
                await entered.wait()
            assert not task.done()
            await hass.auth.async_update_user(admin, group_ids=[])
            release.set()
            result = await task
            assert result["outcome"] == "blocked"
            assert result["reason"] == "connected_unauthorized"
            assert claims == [True]
            assert await state.host.call(state.store.original, original.id) == original
            assert state.host.runtime.clocks[state.target] == anchor
            assert not state.library.service._gateway_fences
            assert not state.host.runtime.operations and not state.host.runtime.targets
            state.notices.assert_not_called()
            state.publish.assert_not_awaited()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
            await hass.auth.async_update_user(admin, group_ids=[GROUP_ID_ADMIN])


@pytest.mark.parametrize("fault", ["lost_reply", "demotion"])
async def test_native_stop_postcommit_fault_stays_uncertain_without_replay(
    hass, playground, native_stop, monkeypatch, fault
):
    state = native_stop
    original = await state.seed("active")
    state.host.runtime.clocks[state.target] = (original.id, 0)
    admin = hass.data["vestahome_test_principals"][True][0]
    call = state.host.call
    committed = []

    async def late(*args, **kwargs):
        value = await call(*args, **kwargs)
        committed.append(True)
        if fault == "lost_reply":
            raise LibraryError("connected_unauthorized")
        await hass.auth.async_update_user(admin, group_ids=[])
        return value

    try:
        with monkeypatch.context() as changes:
            changes.setattr(state.host, "call", late)
            result = await stop(hass, playground, admin)
        assert result["outcome"] == "uncertain" and not result["retry_safe"]
        assert "reason" not in result
        assert committed == [True] and state.calls == ["policy", "targets"]
        retained = await state.host.call(state.store.original, original.id)
        assert retained.status == RunStatus.INTERRUPTED
        assert retained.revision == original.revision + 1
        state.publish.assert_not_awaited()
        state.notices.assert_not_called()
        assert not state.library.service._gateway_fences
        assert not state.host.runtime.operations and not state.host.runtime.targets
    finally:
        await hass.auth.async_update_user(admin, group_ids=[GROUP_ID_ADMIN])


@pytest.mark.parametrize("signals", [1, 2])
async def test_native_stop_cancelled_service_drains_committed_reply_before_gate_release(
    hass, playground, native_stop, monkeypatch, signals
):
    state = native_stop
    original = await state.seed("active")
    admin = hass.data["vestahome_test_principals"][True][0]
    call, execute = state.host.call, native_actions.execute
    entered, release = asyncio.Event(), asyncio.Event()
    captured = {}

    async def tracked(*args, **kwargs):
        captured["task"] = asyncio.current_task()
        return await execute(*args, **kwargs)

    async def held(*args, **kwargs):
        result = await call(*args, **kwargs)
        entered.set()
        await release.wait()
        return result

    with monkeypatch.context() as changes:
        changes.setattr(state.host, "call", held)
        changes.setattr(native_actions, "execute", tracked)
        request = hass.async_create_task(stop(hass, playground, admin))
        try:
            async with asyncio.timeout(5):
                await entered.wait()
            service = captured["task"]
            for _ in range(signals):
                service.cancel()
                await asyncio.sleep(0)
                assert not service.done()
                assert service in state.host.runtime.operations
                assert state.target in state.host.runtime.targets
                assert state.library.service._gateway_fences
        finally:
            release.set()
            await asyncio.gather(request, *captured.values(), return_exceptions=True)
    assert captured["task"].cancelled()
    retained = await state.host.call(state.store.original, original.id)
    assert retained.status == RunStatus.INTERRUPTED
    assert retained.revision == original.revision + 1
    assert state.calls == ["policy", "targets"]
    state.publish.assert_not_awaited()
    state.notices.assert_not_called()
    assert not state.library.service._gateway_fences
    assert not state.host.runtime.operations and not state.host.runtime.targets
