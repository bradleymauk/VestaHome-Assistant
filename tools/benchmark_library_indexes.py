"""Offline candidate indexes over real metadata pages in owned disposable stores."""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import library_catalog_pages, rotation_queries  # noqa: E402
from custom_components.vestahome.domain.hashtags import HashtagSet  # noqa: E402
from custom_components.vestahome.domain.library_names import comparison_key  # noqa: E402
from custom_components.vestahome.domain.saved_rotation import ROOT_ID  # noqa: E402
from custom_components.vestahome.library_recent import time_key  # noqa: E402
from tools.delete_latency_probe import GROUP, Fixture, check_probe_toolchain  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def measure(call, repeats=9):
    values = []
    for _ in range(repeats + 1):
        started = perf_counter()
        result = call()
        values.append((perf_counter() - started) * 1000)
    return round(median(values[1:]), 4), result


def seed(fixture):
    categories = [ROOT_ID, str(UUID(int=701)), str(UUID(int=702))]
    with closing(fixture.repository.database._connect(readonly=False)) as connection:
        for index, identity in enumerate(categories[1:]):
            name = f"Probe category {index}"
            connection.execute(
                "INSERT INTO rotation_categories VALUES(?,?,?,?,1)",
                (identity, name, comparison_key(name).encode(), ROOT_ID),
            )
        rows = connection.execute("SELECT id FROM rotations ORDER BY id").fetchall()
        for index, (identity,) in enumerate(rows):
            category = categories[2 if index % 100 == 99 else 1 if index % 100 >= 90 else 0]
            deleted = int(index % 4 == 0)
            stamp = f"2026-01-01T00:00:{index % 60:02}Z"
            connection.execute(
                "UPDATE rotations SET category_id=?,created_utc=?,deleted=?,payload=json_set("
                "payload,'$.categoryId',?,'$.createdUtc',?,'$.isDeleted',json(?),'$.deletedUtc',?) WHERE id=?",
                (
                    category,
                    stamp,
                    deleted,
                    category,
                    stamp,
                    str(bool(deleted)).lower(),
                    "2026-01-02T00:00:00Z" if deleted else None,
                    identity,
                ),
            )
        for index, identity in enumerate(fixture.ids):
            deleted = int(index % 4 == 0 and index < len(fixture.ids) - 4)
            connection.execute(
                "UPDATE items SET captured_utc=?,trashed=?,deleted_utc=?,deleted_category_name=? WHERE id=?",
                (
                    f"2026-01-01T00:00:{index % 60:02}Z",
                    deleted,
                    "2026-01-02T00:00:00Z" if deleted else None,
                    "Saved" if deleted else None,
                    identity,
                ),
            )
        for (identity,) in connection.execute(
            "SELECT id FROM catalog_overlays ORDER BY id LIMIT 2"
        ).fetchall():
            connection.execute(
                "UPDATE catalog_overlays SET hidden=1,revision=revision+1 WHERE id=?", (identity,)
            )
            connection.execute(
                "INSERT INTO catalog_deletions VALUES(?,?)", (identity, "2026-01-02T00:00:00Z")
            )
        connection.commit()
    roles = fixture.roles.read()
    fixture.roles.change(
        roles["revision"], lambda value: value["groups"].update({GROUP: "Admin"}), lambda: None
    )
    return categories


def run_size(count):
    if type(count) is not int or not 32 <= count <= 2500:
        raise ValueError("Synthetic board count must be 32–2500.")
    fixture = Fixture(count)
    try:
        categories = seed(fixture)
        access = fixture.authority.capture(fixture.actor)
        cases = {}

        def read(catalog, label, call):
            statements = []
            catalog.connection.set_trace_callback(statements.append)
            try:
                result = call(catalog)
            finally:
                catalog.connection.set_trace_callback(None)
            queries = [
                sql
                for sql in statements
                if " AS sort_key" in sql or " FROM rotations r WHERE " in sql
            ]
            if len(queries) != 1:
                raise AssertionError("Expected one production metadata query.")
            cases[label] = queries[0]
            return result

        workloads = {}
        for deleted in (False, True):
            for category_index in (0, 2):
                for late in (False, True):
                    label = f"rotation_{int(deleted)}_{category_index}_{int(late)}"
                    request = dict(
                        op="rotation_items",
                        trashed=deleted,
                        category_id=categories[category_index],
                        tags=HashtagSet(),
                        match_all=True,
                        limit=20,
                    )
                    last = str(UUID(int=100000 + count // 3)) if late else ""
                    workloads[label] = lambda catalog, request=request, last=last: (
                        rotation_queries._page(catalog, access, request, last, 192 * 1024 - 4096)
                    )
        for deleted in (False, True):
            label = "deleted_combined" if deleted else "saved_boards"
            workloads[label] = lambda catalog, deleted=deleted: library_catalog_pages.items(
                catalog,
                trashed=deleted,
                users_only=not deleted,
                recent=True,
                include_details=True,
                limit=32,
            )

            def later_cursor(catalog, deleted=deleted):
                cursor = None
                for _ in range(3):
                    page = library_catalog_pages.items(
                        catalog,
                        trashed=deleted,
                        users_only=not deleted,
                        recent=True,
                        include_details=True,
                        limit=8,
                        cursor=cursor,
                    )
                    if page.next_cursor is None:
                        break
                    cursor = page.next_cursor
                return cursor

            cursor = fixture.repository._transaction(later_cursor, access=access)
            workloads[label + "_late"] = lambda catalog, deleted=deleted, cursor=cursor: (
                library_catalog_pages.items(
                    catalog,
                    trashed=deleted,
                    users_only=not deleted,
                    recent=True,
                    include_details=True,
                    limit=32,
                    cursor=cursor,
                )
            )

        report, expected = {}, {}
        for label, call in workloads.items():
            fixture.repository._transaction(
                lambda catalog, label=label, call=call: read(catalog, label, call), access=access
            )
            elapsed, expected[label] = measure(
                lambda call=call: fixture.repository._transaction(call, access=access)
            )
            report[label] = dict(baseline_page_ms=elapsed)

        with closing(fixture.repository.database._connect(readonly=False)) as connection:
            baseline = {label: connection.execute(sql).fetchall() for label, sql in cases.items()}
            for label, sql in cases.items():
                report[label]["baseline_sql_ms"] = measure(
                    lambda sql=sql: connection.execute(sql).fetchall()
                )[0]
                report[label]["baseline_plan"] = [
                    row[3] for row in connection.execute("EXPLAIN QUERY PLAN " + sql)
                ]

            def write_cost():
                connection.execute("SAVEPOINT probe_write")
                try:
                    connection.execute(
                        "UPDATE items SET captured_utc='2026-01-03T00:00:00Z' WHERE id=?",
                        (fixture.ids[1],),
                    )
                finally:
                    connection.execute("ROLLBACK TO probe_write")
                    connection.execute("RELEASE probe_write")

            baseline_write = measure(write_cost)[0]
            started = perf_counter()
            connection.execute(
                "CREATE INDEX probe_rotation_category ON rotations(category_id,deleted,id)"
            )
            for column in ("captured_utc", "deleted_utc"):
                connection.execute(
                    f"CREATE INDEX probe_{column} ON items(trashed,({time_key(column)}) DESC,id)"
                )
            connection.execute("ANALYZE")
            build_ms = (perf_counter() - started) * 1000
            for label, sql in cases.items():
                elapsed, rows = measure(lambda sql=sql: connection.execute(sql).fetchall())
                if rows != baseline[label]:
                    raise AssertionError("Index changed ordering or metadata.")
                report[label]["indexed_sql_ms"] = elapsed
                report[label]["indexed_plan"] = [
                    row[3] for row in connection.execute("EXPLAIN QUERY PLAN " + sql)
                ]
            connection.commit()
            indexed_write = measure(write_cost)[0]

        for label, call in workloads.items():
            elapsed, result = measure(
                lambda call=call: fixture.repository._transaction(call, access=access)
            )
            if result != expected[label]:
                raise AssertionError("Index changed production page projection.")
            report[label]["indexed_page_ms"] = elapsed
        with closing(fixture.repository.database._connect(readonly=False)) as connection:
            for column in ("captured_utc", "deleted_utc"):
                connection.execute(f"DROP INDEX probe_{column}")
                connection.execute(
                    f"ALTER TABLE items ADD COLUMN {column}_sort INTEGER NOT NULL DEFAULT 1"
                )
                connection.execute(f"UPDATE items SET {column}_sort={time_key(column)}")
                connection.execute(
                    f"CREATE INDEX probe_{column}_stored ON items(trashed,{column}_sort DESC,id)"
                )
            connection.execute("ANALYZE")
            for label in (
                "saved_boards",
                "saved_boards_late",
                "deleted_combined",
                "deleted_combined_late",
            ):
                sql = cases[label]
                for column in ("captured_utc", "deleted_utc"):
                    sql = sql.replace(time_key(column), f"{column}_sort")
                if label.startswith("deleted_combined"):
                    sql = sql.replace(
                        "deleted_utc FROM items", "deleted_utc,deleted_utc_sort FROM items"
                    )
                    original = "(SELECT deleted_utc FROM catalog_deletions WHERE id=o.id)"
                    sql = sql.replace(
                        original + " FROM catalog_overlays",
                        original + "," + time_key(original) + " FROM catalog_overlays",
                    )
                elapsed, rows = measure(lambda sql=sql: connection.execute(sql).fetchall())
                if rows != baseline[label]:
                    raise AssertionError("Stored-key candidate changed order or metadata.")
                report[label]["stored_key_sql_ms"] = elapsed
                report[label]["stored_key_plan"] = [
                    row[3] for row in connection.execute("EXPLAIN QUERY PLAN " + sql)
                ]
            connection.rollback()
        return dict(
            boards=count,
            rotations=count // 2,
            candidate_build_ms=round(build_ms, 3),
            rolled_back_write_ms=dict(baseline=baseline_write, expression_index=indexed_write),
            cases=report,
        )
    finally:
        fixture.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[100, 1000, 2500])
    options = parser.parse_args()
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(
        json.dumps(
            dict(
                kind="offline-library-index-candidates",
                sqlite=sqlite3.sqlite_version,
                scope="Owned synthetic stores; includes metadata transactions, not HA/network/UI or durable migration.",
                cases=[run_size(size) for size in options.sizes],
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
