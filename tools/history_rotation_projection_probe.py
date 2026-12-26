"""Paired metadata-only SQL scan benchmark; disposable data, no HA or credentials."""

import json
import sqlite3
import sys
from statistics import median
from time import perf_counter
from types import SimpleNamespace
from uuid import UUID

from custom_components.vestahome.domain.history_identity import history_key
from custom_components.vestahome.rotation_mixed_history import _RUN_METADATA, _visible_runs
from custom_components.vestahome.rotation_run_records import schema_statements
from tools.validate import deny_network


def seed(count, hidden):
    """Represent already admitted runs in the in-memory History database."""
    connection = sqlite3.connect(":memory:")
    for statement in schema_statements():
        connection.execute(statement)
    definition = json.dumps([[["Blank"] * 22 for _ in range(6)]] * 8)
    for index in range(count):
        identity = str(UUID(int=index + 1))
        connection.execute(
            "INSERT INTO rotation_runs(id,target,request_key,group_id,publisher,name,product,"
            "started_utc,revision,status,source) VALUES(?,?,?,?,?,?,?,?,?,?,'physical')",
            (
                identity,
                "target",
                bytes(32),
                identity,
                None,
                "Synthetic",
                "Flagship",
                "2026-11-25T00:00:00Z",
                1,
                "completed",
            ),
        )
        connection.execute(
            "INSERT INTO rotation_run_definitions VALUES(?,?)",
            (identity, definition),
        )
        connection.execute(
            "INSERT INTO rotation_run_slots VALUES(?,?,?,?,?,?)",
            (identity, 0, identity, 0, "published", "2026-11-25T00:00:00Z"),
        )
        if index < hidden:
            connection.execute(
                "INSERT INTO rotation_history_hidden VALUES(?)",
                (history_key("rotation", identity),),
            )
    return SimpleNamespace(connection=connection, rotation_schema="main")


def prior(records):
    rows = []
    for row in records.connection.execute(_RUN_METADATA):
        key = history_key("rotation", row[0])
        if (
            records.connection.execute(
                "SELECT 1 FROM rotation_history_hidden WHERE id=?", (key,)
            ).fetchone()
            is None
        ):
            rows.append((key, *row))
    return rows


def main():
    if sys.version_info[:3] != (3, 14, 8):
        raise RuntimeError("Use the repository-pinned Python.")
    sys.addaudithook(deny_network)
    cases = []
    for count, hidden in [(256, 0), (256, 240), (2048, 2048)]:
        records = seed(count, hidden)
        try:
            paths = (
                lambda records=records: prior(records),
                lambda records=records: list(_visible_runs(records)),
            )
            expected = sorted(paths[0]())
            samples = ([], [])
            for iteration in range(12):
                for index in (0, 1) if iteration % 2 else (1, 0):
                    started = perf_counter()
                    result = paths[index]()
                    samples[index].append((perf_counter() - started) * 1000)
                    if sorted(result) != expected:
                        raise AssertionError("Visible History metadata changed.")
            cases.append(
                dict(
                    runs=count,
                    hidden=hidden,
                    before_ms=median(samples[0]),
                    after_ms=median(samples[1]),
                    identical=True,
                )
            )
        finally:
            records.connection.close()
    print(json.dumps(dict(cases=cases, live_latency_claim=False), indent=2))


if __name__ == "__main__":
    main()
