"""Synthetic Library fixtures/measurements; never accepts a production data path."""

import json
import sqlite3
import time
import tracemalloc
from contextlib import closing
from uuid import UUID

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_names import comparison_key
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.values import LOGICAL_VALUES
from custom_components.vestahome.library_database import LibraryDatabase
from custom_components.vestahome.library_repository import SqliteLibrary

SIZES = (1000, 2000, 2500)
MIB = 1024 * 1024


def seed(path, count, *, single_category=False, all_active=False):
    """Bulk fixture generation is not a public ingestion/per-save benchmark."""
    LibraryDatabase(path).create()
    store = SqliteLibrary(path)
    categories = (
        []
        if single_category
        else [store.add_category(f"Fixture category {index}") for index in range(31)]
    )
    categories.append(store.get_category(SAVED_CATEGORY_ID))
    longest = max(LOGICAL_VALUES, key=lambda value: (len(value), value))
    message = LogicalMessage([[longest] * 22 for _ in range(6)])
    payload = message.to_json()

    def rows():
        for index in range(1, count + 1):
            category = categories[index % len(categories)]
            name = "\u03a9" * 70 + f"{index:06}"
            trashed = int(not all_active and index % 5 == 0)
            yield (
                str(UUID(int=1000 + index)),
                name,
                comparison_key(name).encode("utf-8"),
                category.id,
                payload,
                "2026-01-01T00:00:00Z",
                index,
                1,
                trashed,
                "2026-01-01T00:00:00Z" if trashed else None,
                "Flagship",
                category.name if trashed else None,
            )

    with closing(sqlite3.connect(path, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("BEGIN IMMEDIATE")
        connection.executemany(
            "INSERT INTO items (id,name,name_key,category_id,payload,captured_utc,rank,revision,trashed,deleted_utc,device_type,deleted_category_name) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            rows(),
        )
        connection.execute(
            "UPDATE collection SET generation=generation+?,next_order=?", (count, count)
        )
        connection.execute("COMMIT")
    original = store.get(str(UUID(int=1001)))
    for index in range(256):
        token = store.prepare("rename", original.id, original.revision, original.name)
        if index % 2:
            store.execute(token, "rename", original.id, original.revision, original.name)
    return store, len(payload.encode("utf-8"))


def measured(operation, *, memory=False):
    if memory:
        tracemalloc.start(1)
    started = time.perf_counter()
    try:
        result = operation()
        elapsed = time.perf_counter() - started
        peak = tracemalloc.get_traced_memory()[1] if memory else None
        return result, {"seconds": round(elapsed, 6), "python_peak_bytes": peak}
    finally:
        if memory:
            tracemalloc.stop()


def walk(store, *, trashed=False):
    cursor, count, previous = None, 0, None
    while True:
        previous_cursor = cursor
        page = store.page_items(
            trashed=trashed, limit=64, cursor=cursor, include_details=not trashed
        )
        if not 1 <= len(page.entries) <= 64:
            raise AssertionError("Synthetic page cardinality failed")
        for entry in page.entries:
            if not trashed and (not entry.captured_utc or not entry.category_name):
                raise AssertionError("Synthetic saved details missing")
            # IDs are ascending with seeded rank, so descending UUID proves exact
            # traversal without retaining a collection-sized identity set.
            current = UUID(entry.id).int
            if previous is not None and current >= previous:
                raise AssertionError("Synthetic page order failed")
            previous = current
            count += 1
        cursor = page.next_cursor
        if cursor is None:
            return count, previous_cursor


def scale(path, count):
    store, payload_bytes = seed(path, count)
    _, startup = measured(store.validate_startup)
    _, startup_traced = measured(store.validate_startup, memory=True)
    page, first_page = measured(
        lambda: store.page_items(limit=64, include_details=True), memory=True
    )
    _, continuation = measured(
        lambda: store.page_items(limit=64, cursor=page.next_cursor, include_details=True),
        memory=True,
    )
    (active, last_cursor), traversal = measured(lambda: walk(store))
    (deleted, _), deleted_traversal = measured(lambda: walk(store, trashed=True))
    deep, deep_page = measured(
        lambda: store.page_items(limit=64, cursor=last_cursor, include_details=True), memory=True
    )
    tail, tail_page = measured(
        lambda: store.page_items(limit=64, backwards=True, include_details=True), memory=True
    )
    if tail.next_cursor is not None or tail.entries[-len(deep.entries) :] != deep.entries:
        raise AssertionError("Synthetic tail-page identity failed")
    _, reverse_page = measured(
        lambda: store.page_items(
            limit=64, cursor=tail.previous_cursor, backwards=True, include_details=True
        ),
        memory=True,
    )
    if active + deleted != count or deleted != count // 5:
        raise AssertionError("Synthetic fixture count failed")
    categories, category_counts = measured(
        lambda: store.page_categories(limit=64, include_counts=True), memory=True
    )
    if (
        len(categories.entries) != 32
        or categories.counts.active != active
        or categories.counts.deleted != deleted
        or sum(entry.active_count for entry in categories.entries) != active
        or sum(entry.deleted_count for entry in categories.entries) != deleted
    ):
        raise AssertionError("Synthetic category counts failed")
    args = ("create", "Measurement command", SAVED_CATEGORY_ID, LogicalMessage.blank())
    token, prepare = measured(lambda: store.prepare(*args))
    result, create = measured(lambda: store.execute(token, *args), memory=True)
    replay, reconcile = measured(lambda: store.execute(token, *args))
    if replay != result:
        raise AssertionError("Synthetic receipt replay failed")
    target = store.get(result.references[0][0])
    overwrite_args = ("overwrite", target.id, target.revision, LogicalMessage.blank())
    overwrite_token = store.prepare(*overwrite_args)
    overwritten, overwrite = measured(
        lambda: store.execute(overwrite_token, *overwrite_args), memory=True
    )
    if len(overwritten.references) != 2:
        raise AssertionError("Synthetic overwrite archive failed")
    destination = path.with_name("backup.sqlite3")
    _, backup = measured(lambda: store.database.backup(destination))
    copied = SqliteLibrary(destination)
    copied.validate_startup()
    if copied.reconcile(overwrite_token) != overwritten:
        raise AssertionError("Synthetic coherent backup failed")
    # These are broad reproducibility guards, not hardware-independent UX SLAs.
    points = (
        first_page,
        continuation,
        deep_page,
        tail_page,
        reverse_page,
        category_counts,
        create,
        overwrite,
    )
    if startup_traced["python_peak_bytes"] > 16 * MIB or any(
        value["python_peak_bytes"] > 2 * MIB for value in points
    ):
        raise AssertionError("Synthetic bounded-memory guard failed")
    if any(value["seconds"] > 5 for value in points):
        raise AssertionError("Synthetic point-operation guard failed")
    if max(traversal["seconds"], deleted_traversal["seconds"]) > 60:
        raise AssertionError("Synthetic traversal guard failed")
    return {
        "items": count,
        "categories": 32,
        "deleted_items": deleted,
        "payload_bytes": payload_bytes,
        "database_bytes": path.stat().st_size,
        "startup": startup,
        "startup_traced": startup_traced,
        "receipt_rows": 256,
        "first_page": first_page,
        "continuation": continuation,
        "deep_page": deep_page,
        "tail_page": tail_page,
        "reverse_page": reverse_page,
        "category_counts": category_counts,
        "active_traversal": traversal,
        "deleted_traversal": deleted_traversal,
        "prepare": prepare,
        "create": create,
        "reconcile": reconcile,
        "overwrite": overwrite,
        "backup": backup,
        "backup_bytes": destination.stat().st_size,
        "sqlite": sqlite3.sqlite_version,
    }


def report(value):
    """Only synthetic counts/timings: never paths, names, tokens or board payloads."""
    print(json.dumps(value, sort_keys=True), flush=True)


def ordering_scale(path, count):
    """Admit an exact full-category permutation at every owner-selected test size."""
    store, _ = seed(path, count, single_category=True, all_active=True)
    order = tuple(str(UUID(int=1000 + index)) for index in range(1, count + 1))
    original_generation = store.generation
    original_page = store.page_items(category_id=SAVED_CATEGORY_ID)
    # Invalid complete permutations must fail atomically even beyond the old
    # 512-identity admission envelope. Never silently chunk or drop identities.
    invalid = (
        (order[:-1], original_generation),
        (order[:-1] + (order[0],), original_generation),
        (order[:-1] + (str(UUID(int=999)),), original_generation),
        (order, original_generation - 1),
    )
    for identities, generation in invalid:
        rejected = ("reorder_items", SAVED_CATEGORY_ID, identities, generation)
        reserved = store.prepare(*rejected)
        try:
            store.execute(reserved, *rejected)
        except LibraryError:
            pass
        else:
            raise AssertionError("Synthetic invalid exact-order admission succeeded")
        if (
            store.generation != original_generation
            or store.page_items(category_id=SAVED_CATEGORY_ID) != original_page
            or store.reconcile(reserved) is not None
        ):
            raise AssertionError("Synthetic rejected exact-order changed state")
    args = ("reorder_items", SAVED_CATEGORY_ID, order, original_generation)
    token, admission = measured(lambda: store.prepare(*args), memory=True)
    result, commit = measured(lambda: store.execute(token, *args), memory=True)
    if result.generation != original_generation + 1:
        raise AssertionError("Synthetic exact-order generation failed")
    seen, cursor = 0, None
    while True:
        page = store.page_items(category_id=SAVED_CATEGORY_ID, limit=64, cursor=cursor)
        for entry in page.entries:
            seen += 1
            if entry.id != str(UUID(int=1000 + seen)) or entry.revision != 2:
                raise AssertionError("Synthetic exact-order membership/revision failed")
        cursor = page.next_cursor
        if cursor is None:
            break
    if seen != count or store.execute(token, *args) != result:
        raise AssertionError("Synthetic exact-order replay failed")
    noop_args = ("reorder_items", SAVED_CATEGORY_ID, order, result.generation)
    noop = store.execute(store.prepare(*noop_args), *noop_args)
    if noop.generation != result.generation:
        raise AssertionError("Synthetic exact-order no-op failed")
    store.validate_startup()
    if max(admission["python_peak_bytes"], commit["python_peak_bytes"]) > 16 * MIB:
        raise AssertionError("Synthetic exact-order memory guard failed")
    if max(admission["seconds"], commit["seconds"]) > 15:
        raise AssertionError("Synthetic exact-order time guard failed")
    return {"ordering_items": count, "admission": admission, "commit": commit}
