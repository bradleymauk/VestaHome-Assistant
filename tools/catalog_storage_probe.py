"""Combined catalog/user measurements in owned synthetic files, never HA data."""

import sqlite3
from contextlib import closing
from itertools import chain
from pathlib import Path
from uuid import UUID

from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.library_names import comparison_key
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.values import LOGICAL_VALUES
from custom_components.vestahome.library_catalog_repository import CatalogRepository
from custom_components.vestahome.library_catalog_schema import (
    baseline,
    initialize_catalog_candidate,
)
from custom_components.vestahome.library_database import LibraryDatabase, _reserve
from tools.library_storage_probe import MIB, SIZES, measured

ROOT = Path(__file__).resolve().parents[1]


def seed(path, count, *, concentrated=False):
    """Bulk synthetic SQL is not a public ingestion/throughput benchmark."""
    if type(count) is not int or not 64 <= count <= SIZES[-1]:
        raise ValueError("Invalid synthetic catalog size")
    text = (ROOT / "custom_components/vestahome/graphic-catalog-v1.json").read_text(
        encoding="utf-8"
    )
    catalog, _ = baseline(text)
    users = count - len(catalog.assets)
    _reserve(path)
    longest = max(LOGICAL_VALUES, key=len)
    payload = LogicalMessage([[longest] * 22 for _ in range(6)]).to_json()
    with closing(LibraryDatabase(path)._connect(readonly=False)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        initialize_catalog_candidate(connection, text, str(UUID(int=999)))
        if concentrated:
            connection.execute(
                "UPDATE catalog_overlays SET category_id=?,revision=revision+1",
                (SAVED_CATEGORY_ID,),
            )
        categories = connection.execute(
            "SELECT id,name FROM categories ORDER BY position"
        ).fetchall()

        def rows():
            for index in range(1, users + 1):
                category, category_name = (
                    categories[index % len(categories)]
                    if not concentrated
                    else (SAVED_CATEGORY_ID, "Saved")
                )
                name = "\u03a9" * 70 + f"{index:06}"
                trashed = int(not concentrated and index % 5 == 0)
                yield (
                    str(UUID(int=1000 + index)),
                    name,
                    comparison_key(name).encode("utf-8"),
                    category,
                    payload,
                    "2026-01-01T00:00:00Z",
                    len(catalog.assets) + index,
                    1,
                    trashed,
                    "2026-01-01T00:00:00Z" if trashed else None,
                    "Flagship",
                    category_name if trashed else None,
                )

        connection.executemany("INSERT INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows())
        connection.execute("UPDATE collection SET generation=?,next_order=?", (count, count))
        connection.execute("COMMIT")
    store = CatalogRepository(path, text)
    store.validate_startup()
    target = store.get(str(UUID(int=1001)))
    for index in range(256):
        token = store.prepare("rename", target.id, target.revision, target.name)
        if index % 2:
            store.execute(token, "rename", target.id, target.revision, target.name)
    return store, catalog, users


def walk(store, expected, *, trashed=False, revisions=None, users_only=False):
    """Assert every identity with only a page, cursor and streaming expectation."""
    expected = iter(expected)
    count, cursor, last_cursor = 0, None, None
    while True:
        page = store.page_items(
            trashed=trashed,
            limit=64,
            cursor=cursor,
            users_only=users_only,
            include_details=users_only and not trashed,
        )
        if not 1 <= len(page.entries) <= 64:
            raise AssertionError("Synthetic combined page bound failed")
        for entry in page.entries:
            if users_only and entry.is_original:
                raise AssertionError("Synthetic saved projection included an original")
            if users_only and not trashed and (not entry.captured_utc or not entry.category_name):
                raise AssertionError("Synthetic saved details missing")
            if entry.id != next(expected, None):
                raise AssertionError("Synthetic combined identity walk failed")
            if revisions is not None and entry.revision != revisions[0 if entry.is_original else 1]:
                raise AssertionError("Synthetic combined revision walk failed")
            count += 1
        if page.next_cursor is None:
            if next(expected, None) is not None:
                raise AssertionError("Synthetic combined walk truncated")
            return count, last_cursor
        cursor = last_cursor = page.next_cursor


def scale(path, count):
    store, catalog, users = seed(path, count)
    _, startup = measured(store.validate_startup)
    _, startup_traced = measured(store.validate_startup, memory=True)
    first, first_page = measured(lambda: store.page_items(limit=64), memory=True)
    _, continuation = measured(
        lambda: store.page_items(limit=64, cursor=first.next_cursor), memory=True
    )
    expected_active = chain(
        (str(UUID(int=1000 + index)) for index in range(users, 0, -1) if index % 5),
        (asset.identity for asset in catalog.assets),
    )
    (active, last), active_walk = measured(lambda: walk(store, expected_active))
    expected_deleted = (
        str(UUID(int=1000 + index)) for index in range(users, 0, -1) if index % 5 == 0
    )
    (deleted, _), deleted_walk = measured(lambda: walk(store, expected_deleted, trashed=True))
    deep, deep_page = measured(lambda: store.page_items(limit=64, cursor=last), memory=True)
    tail, tail_page = measured(lambda: store.page_items(limit=64, backwards=True), memory=True)
    if tail.next_cursor is not None or tail.entries[-len(deep.entries) :] != deep.entries:
        raise AssertionError("Synthetic catalog tail-page identity failed")
    _, reverse_page = measured(
        lambda: store.page_items(limit=64, cursor=tail.previous_cursor, backwards=True), memory=True
    )
    page, counts = measured(
        lambda: store.page_categories(limit=64, include_counts=True), memory=True
    )
    if (
        active + deleted != count
        or deleted != users // 5
        or page.counts.active != active
        or page.counts.deleted != deleted
        or sum(entry.active_count for entry in page.entries) != active
        or sum(entry.deleted_count for entry in page.entries) != deleted
    ):
        raise AssertionError("Synthetic combined counts failed")
    _, user_first_page = measured(
        lambda: store.page_items(users_only=True, include_details=True, limit=64), memory=True
    )
    user_page, user_counts = measured(
        lambda: store.page_categories(users_only=True, limit=64, include_counts=True), memory=True
    )
    expected_users = (str(UUID(int=1000 + index)) for index in range(users, 0, -1) if index % 5)
    (visible_users, _), user_walk = measured(lambda: walk(store, expected_users, users_only=True))
    if (
        visible_users != active - len(catalog.assets)
        or user_page.counts.active != visible_users
        or user_page.counts.deleted != deleted
        or sum(entry.active_count for entry in user_page.entries) != visible_users
    ):
        raise AssertionError("Synthetic saved projection counts failed")
    original = catalog.assets[1].identity
    args = ("replace_original", store.review_original(original), LogicalMessage.blank())
    token = store.prepare(*args)
    first_result, replacement = measured(lambda: store.execute(token, *args), memory=True)
    overwrite_args = ("replace_original", store.review_original(original), LogicalMessage.blank())
    overwrite_token = store.prepare(*overwrite_args)
    outcome, overwrite = measured(
        lambda: store.execute(overwrite_token, *overwrite_args), memory=True
    )
    if (
        len(first_result.references) != 1
        or len(outcome.references) != 2
        or store.execute(overwrite_token, *overwrite_args) != outcome
    ):
        raise AssertionError("Synthetic catalog replacement replay failed")
    destination = path.with_name("catalog-backup.sqlite3")
    _, backup = measured(lambda: store.backup(destination))
    copied = CatalogRepository(destination, store.text)
    copied.validate_startup()
    if copied.reconcile(overwrite_token) != outcome or copied.get_original(
        original
    ) != store.get_original(original):
        raise AssertionError("Synthetic catalog backup failed")
    points = (
        first_page,
        continuation,
        deep_page,
        tail_page,
        reverse_page,
        counts,
        user_first_page,
        user_counts,
        replacement,
        overwrite,
    )
    if startup_traced["python_peak_bytes"] > 16 * MIB or any(
        value["python_peak_bytes"] > 2 * MIB for value in points
    ):
        raise AssertionError("Synthetic catalog memory guard failed")
    if (
        any(value["seconds"] > 5 for value in points)
        or max(active_walk["seconds"], deleted_walk["seconds"], user_walk["seconds"]) > 60
    ):
        raise AssertionError("Synthetic catalog time guard failed")
    return {
        "combined_items": count,
        "user_items": users,
        "originals": len(catalog.assets),
        "startup": startup,
        "startup_traced": startup_traced,
        "first_page": first_page,
        "continuation": continuation,
        "deep_page": deep_page,
        "tail_page": tail_page,
        "reverse_page": reverse_page,
        "category_counts": counts,
        "active_walk": active_walk,
        "deleted_walk": deleted_walk,
        "user_first_page": user_first_page,
        "user_counts": user_counts,
        "user_walk": user_walk,
        "replacement": replacement,
        "overwrite": overwrite,
        "backup": backup,
        "database_bytes": path.stat().st_size,
        "sqlite": sqlite3.sqlite_version,
    }


def ordering_scale(path, count):
    store, catalog, users = seed(path, count, concentrated=True)
    order = tuple(
        chain(
            (asset.identity for asset in reversed(catalog.assets)),
            (str(UUID(int=1000 + index)) for index in range(1, users + 1)),
        )
    )
    generation = store.page_items().generation
    original_page = store.page_items(category_id=SAVED_CATEGORY_ID)
    for identities, fence in (
        (order[:-1], generation),
        (order[:-1] + (order[0],), generation),
        (order[:-1] + (str(UUID(int=888)),), generation),
        (order, generation - 1),
    ):
        args = ("reorder_items", SAVED_CATEGORY_ID, identities, fence)
        token = store.prepare(*args)
        try:
            store.execute(token, *args)
        except LibraryError:
            pass
        else:
            raise AssertionError("Synthetic combined invalid permutation accepted")
        if (
            store.page_items(category_id=SAVED_CATEGORY_ID) != original_page
            or store.reconcile(token) is not None
        ):
            raise AssertionError("Synthetic combined rejection changed records")
    args = ("reorder_items", SAVED_CATEGORY_ID, order, generation)
    token, admission = measured(lambda: store.prepare(*args), memory=True)
    result, commit = measured(lambda: store.execute(token, *args), memory=True)
    if result.generation != generation + 1 or walk(store, order, revisions=(3, 2))[0] != count:
        raise AssertionError("Synthetic combined order failed")
    if store.execute(token, *args) != result:
        raise AssertionError("Synthetic combined order replay failed")
    noop = ("reorder_items", SAVED_CATEGORY_ID, order, result.generation)
    if store.execute(store.prepare(*noop), *noop).generation != result.generation:
        raise AssertionError("Synthetic combined order no-op failed")
    store.validate_startup()
    if (
        max(admission["python_peak_bytes"], commit["python_peak_bytes"]) > 16 * MIB
        or max(admission["seconds"], commit["seconds"]) > 15
    ):
        raise AssertionError("Synthetic combined ordering guard failed")
    return {"combined_ordering_items": count, "admission": admission, "commit": commit}
