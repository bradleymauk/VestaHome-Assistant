"""Barrier-driven real scheduler/SQLite contention, no HA or production paths."""

import asyncio
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.domain.library import LibraryError  # noqa: E402
from custom_components.vestahome.library_work import LibraryWork  # noqa: E402
from tests.test_animation_player import SocketFreeTestLoop  # noqa: E402
from tools.delete_latency_probe import Fixture, check_probe_toolchain  # noqa: E402
from tools.validate import deny_network  # noqa: E402


async def scenario(hold_ms, *, revoke=False, cancel_late=False):
    async with asyncio.timeout(15):
        return await _scenario(hold_ms, revoke=revoke, cancel_late=cancel_late)


async def _scenario(hold_ms, *, revoke=False, cancel_late=False):
    """Already admitted readers drain; a waiting writer fences all later reads."""
    fixture = None
    pool = ThreadPoolExecutor(max_workers=4)
    releases = asyncio.Event()
    entered = [asyncio.Event() for _ in range(4)]
    starts, measured = [], {}
    pending = []

    async def worker(call):
        # Poll the actual owned future without event-loop wake-up sockets.
        future = pool.submit(call)
        while not future.done():
            await asyncio.sleep(0.001)
        return future.result()

    async def perform(call):
        try:
            return await call()
        except LibraryError as error:
            return error.code

    work = LibraryWork(perform, lambda code, **_: code, lambda _: None, lambda: None)

    def submit(label, call, *, read):
        queued = perf_counter()

        async def run():
            measured[label] = dict(wait_ms=(perf_counter() - queued) * 1000)
            return await call()

        def ready():
            starts.append(label)

        result = work.submit(run, ready, read=read)
        pending.append(result)
        return result

    async def earlier(index):
        # Hold completion after a real read. The imposed delay is a model input,
        # not a measured SQLite/HA read latency.
        def read():
            with closing(fixture.repository.database._connect(readonly=True)) as connection:
                connection.execute("BEGIN")
                value = connection.execute("SELECT generation FROM collection").fetchone()[0]
                connection.execute("COMMIT")
                return value

        result = await worker(read)
        entered[index].set()
        await releases.wait()
        return result

    try:
        fixture = await worker(lambda: Fixture(32))
        for index in range(4):
            submit(f"earlier-{index}", lambda index=index: earlier(index), read=True)
        for event in entered:
            await event.wait()
        policy = await worker(lambda: fixture.request("policy"))
        request = dict(
            command="delete",
            arguments=dict(identity=fixture.ids[0], revision="1"),
            generation=policy["generation"],
            collection=policy["collection"],
        )

        async def prepare():
            try:
                return await worker(lambda: fixture.request("prepare", **request))
            except LibraryError as error:
                return error.code

        preparation = submit("delete-prepare", prepare, read=False)
        late = [
            submit(f"late-{index}", lambda: worker(lambda: fixture.request("policy")), read=True)
            for index in range(5)
        ]
        if cancel_late:
            work.cancel_queued(late[-1])
        if starts != [f"earlier-{index}" for index in range(4)]:
            raise AssertionError("Queued writer/read started before active readers drained.")
        if revoke:
            value = await worker(fixture.roles.read)
            await worker(
                lambda: fixture.roles.change(
                    value["revision"],
                    lambda row: row["computers"]["probe"].update(approved=False),
                    lambda: None,
                )
            )
        await asyncio.sleep(hold_ms / 1000)
        releases.set()
        prepared = await preparation
        # A revoked probe is expected to reject later policy reads too.
        await asyncio.gather(*pending, return_exceptions=True)
        if starts[4] != "delete-prepare" or len(work.pending) or work.active:
            raise AssertionError("FIFO writer fence or drainage failed.")
        if cancel_late and "late-4" in starts:
            raise AssertionError("Cancelled queued read executed.")
        if revoke:
            if prepared != "connected_unauthorized":
                raise AssertionError("Queued write ignored fresh revocation.")

            def sequence():
                with closing(fixture.repository.database._connect(readonly=True)) as connection:
                    return connection.execute(
                        "SELECT operation_sequence FROM collection"
                    ).fetchone()[0]

            from custom_components.vestahome.library_receipts import RECEIPT_WINDOW

            if await worker(sequence) != RECEIPT_WINDOW:
                raise AssertionError("Denied queued write reserved a receipt.")
            recovered = False
        else:
            result = await worker(lambda: fixture.execute(prepared, request))
            original = await worker(lambda: fixture.request("reconcile", token=prepared["token"]))
            recovered = {key: result[key] for key in original} == original
            if not recovered or result["references"] != [[fixture.ids[0], "2"]]:
                raise AssertionError("Contended delete receipt/recovery failed.")
        return dict(
            imposed_reader_hold_ms=hold_ms,
            revoked=revoke,
            cancelled_late=cancel_late,
            start_order=starts,
            writer_wait_ms=round(measured["delete-prepare"]["wait_ms"], 3),
            recovered_original=recovered,
        )
    finally:
        releases.set()
        await asyncio.gather(*pending, return_exceptions=True)
        pool.shutdown(wait=True)
        if fixture is not None:
            fixture.close()


def main():
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    with asyncio.Runner(loop_factory=SocketFreeTestLoop) as runner:
        cases = [runner.run(scenario(hold)) for hold in (0, 25, 100)]
        cases += [runner.run(scenario(0, revoke=True)), runner.run(scenario(25, cancel_late=True))]
    print(json.dumps(dict(kind="offline-delete-queue", cases=cases), indent=2))


if __name__ == "__main__":
    main()
