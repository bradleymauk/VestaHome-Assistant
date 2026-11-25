"""Real HA HTTP/WS remains responsive while a disposable async adapter waits."""

import asyncio
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from time import monotonic

import aiohttp
import pytest

from tools.isolation_probe_worker import MARKER, ROOT

WORKER = Path(__file__).parents[1] / "tools/isolation_probe_worker.py"


def prepare(directory):
    directory.mkdir()
    assert directory.resolve().is_relative_to(ROOT.resolve())
    (directory / MARKER).write_bytes(b"synthetic-only")
    path = directory / "claims.sqlite3"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE claims(id INTEGER PRIMARY KEY,state TEXT)")
        connection.commit()
    return path


def lock(path):
    connection = sqlite3.connect(path, check_same_thread=False)
    connection.execute("BEGIN IMMEDIATE")
    return connection


def external_heartbeat(origin, token):
    """The client and its deadline run outside HA's event loop."""

    async def probe():
        samples = []
        async with aiohttp.ClientSession(
            trust_env=False, timeout=aiohttp.ClientTimeout(total=3)
        ) as client:
            for _ in range(3):
                started = monotonic()
                async with client.get(origin + "/") as reply:
                    assert reply.status == 200
                    await reply.read()
                async with client.ws_connect(origin + "/api/websocket") as websocket:
                    assert (await websocket.receive_json())["type"] == "auth_required"
                    await websocket.send_json({"type": "auth", "access_token": token})
                    assert (await websocket.receive_json())["type"] == "auth_ok"
                    await websocket.send_json({"id": 1, "type": "vestahome/capabilities"})
                    result = await websocket.receive_json()
                    assert result["id"] == 1 and result["success"]
                samples.append(monotonic() - started)
        return samples

    return asyncio.run(probe())


def claims(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        return connection.execute("SELECT id,state FROM claims").fetchall()


@pytest.mark.parametrize("fault", ["non_yielding", "hung_store", "before_admission", "after_claim"])
async def test_real_ha_survives_stalled_and_crashed_worker(installation, hass, fault):
    _client, origin, token, _entry_id = installation
    path = await asyncio.to_thread(prepare, Path(hass.config.config_dir) / "worker-proof")
    locked = await asyncio.to_thread(lock, path) if fault == "hung_store" else None
    process = None
    waiter = None
    try:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            "-B",
            "-W",
            "error",
            str(WORKER),
            str(path),
            fault,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        waiter = asyncio.create_task(process.wait(), name="disposable-worker-adapter")
        if fault in {"non_yielding", "hung_store"}:
            assert await asyncio.wait_for(process.stdout.readline(), 5) == b"waiting\n"
            assert not waiter.done()
        else:
            assert await asyncio.wait_for(asyncio.shield(waiter), 5) == (
                17 if fault == "before_admission" else 18
            )
        durations = await asyncio.wait_for(asyncio.to_thread(external_heartbeat, origin, token), 12)
        assert len(durations) == 3 and max(durations) < 3
        if fault in {"non_yielding", "hung_store"}:
            assert not waiter.done()
        assert await asyncio.to_thread(claims, path) == (
            [(1, "uncertain")] if fault == "after_claim" else []
        )
    finally:
        if process is not None and process.returncode is None:
            process.kill()
        if waiter is not None:
            await asyncio.wait_for(waiter, 5)
        if locked is not None:
            await asyncio.to_thread(locked.close)
