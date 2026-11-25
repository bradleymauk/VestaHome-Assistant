"""Measure unchanged attribution replay in disposable SQLite only; no live paths."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from custom_components.vestahome import attribution_store
from custom_components.vestahome.library_database import LibraryStorageError
from tools.delete_latency_probe import check_probe_toolchain
from tools.validate import deny_network


def measure(count):
    with TemporaryDirectory(prefix="vestahome-attribution-startup-") as directory:
        store = attribution_store.AttributionStore(Path(directory) / "actors.sqlite3")
        records = tuple(
            ("create_board", f"synthetic-{index}", "synthetic-actor") for index in range(count)
        )
        store.record("native_boards", records)
        before = store.snapshot()
        connect = sqlite3.connect
        writes = 0

        def opened(*args, **kwargs):
            connection = connect(*args, **kwargs)

            def trace(statement):
                nonlocal writes
                if statement == "BEGIN IMMEDIATE":
                    writes += 1

            connection.set_trace_callback(trace)
            return connection

        samples = []
        with patch.object(attribution_store.sqlite3, "connect", opened):
            for _ in range(5):
                started = perf_counter()
                store.record("native_boards", records)
                samples.append((perf_counter() - started) * 1000)
        with closing(connect(store.path, autocommit=True)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            started = perf_counter()
            blocked = False
            try:
                store.record("native_boards", records)
            except LibraryStorageError:
                blocked = True
            locked_ms = (perf_counter() - started) * 1000
            writer.execute("ROLLBACK")
        if before != store.snapshot():
            raise AssertionError("Unchanged replay changed attribution metadata.")
        return dict(
            records=count,
            samples_ms=samples,
            median_ms=median(samples),
            write_reservations=writes,
            reserved_writer_blocked=blocked,
            reserved_writer_ms=locked_ms,
        )


def main():
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(json.dumps(dict(samples=[measure(count) for count in (1, 64, 200)]), indent=2))


if __name__ == "__main__":
    main()
