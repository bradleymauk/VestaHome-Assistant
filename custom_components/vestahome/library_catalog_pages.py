"""Bounded combined or user-only metadata pages; no payload reads or wire API."""

from dataclasses import dataclass, replace

from . import library_pages
from .domain._library_names import SAVED_CATEGORY_ID
from .domain.library import LibraryError, _identity
from .domain.library_names import comparison_key, normalize_name
from .library_database import LibraryStorageError
from .library_recent import time_key
from .library_records import _timestamp


@dataclass(frozen=True, slots=True, repr=False)
class CatalogSummary:
    id: str
    name: str
    revision: int
    category_id: str
    is_original: bool
    captured_utc: str | None = None
    category_name: str | None = None
    deleted_utc: str | None = None
    catalog_rank: int | None = None


@dataclass(frozen=True, slots=True, repr=False)
class CatalogPage:
    generation: int
    entries: tuple[CatalogSummary, ...]
    next_cursor: library_pages.PageCursor | None
    previous_cursor: library_pages.PageCursor | None = None


def items(
    catalog,
    *,
    category_id=None,
    trashed=False,
    limit=32,
    cursor=None,
    users_only=False,
    include_details=False,
    backwards=False,
    recent=False,
    visibility=None,
    show_deleted_originals=True,
):
    catalog.guard()
    records, connection = catalog.records, catalog.connection
    if (
        type(limit) is not int
        or not 1 <= limit <= library_pages.PAGE_SIZE
        or type(trashed) is not bool
        or type(users_only) is not bool
        or type(include_details) is not bool
        or type(backwards) is not bool
        or type(recent) is not bool
        or (
            include_details
            and not (users_only or trashed or getattr(records, "product_scope", None) == "Note")
        )
        or (recent and not (users_only or trashed))
    ):
        raise LibraryError("invalid_page")
    include_originals = not trashed or (show_deleted_originals and catalog.has_mutable_originals)
    if users_only or not include_originals:
        query = "catalog-user-items" if users_only else "catalog-items"
        scope = (
            f"{query}-recent" if recent else query,
            category_id,
            trashed,
        )
        if cursor is not None:
            if type(cursor) is not library_pages.PageCursor or cursor.scope != scope:
                raise LibraryError("invalid_page_cursor")
            cursor = replace(
                cursor, scope=("items-recent" if recent else "items", category_id, trashed)
            )
        page = library_pages.page(
            records,
            category_id=category_id,
            trashed=trashed,
            limit=limit,
            cursor=cursor,
            include_details=include_details,
            backwards=backwards,
            recent=recent,
            visibility=visibility,
        )
        return CatalogPage(
            page.generation,
            tuple(
                CatalogSummary(
                    entry.id,
                    entry.name,
                    entry.revision,
                    entry.category_id,
                    False,
                    entry.captured_utc,
                    entry.category_name,
                    entry.deleted_utc,
                    catalog_rank=entry.rank if not users_only else None,
                )
                for entry in page.entries
            ),
            replace(page.next_cursor, scope=scope) if page.next_cursor else None,
            replace(page.previous_cursor, scope=scope) if page.previous_cursor else None,
        )
    if category_id is not None:
        category_id = _identity(category_id)
        records.category_state(category_id)
    scope = ("catalog-items-recent" if recent else "catalog-items", category_id, trashed)
    collection = connection.execute(
        "SELECT collection_id FROM collection WHERE singleton=1"
    ).fetchone()[0]
    if cursor is not None:
        if (
            type(cursor) is not library_pages.PageCursor
            or cursor.collection_id != collection
            or cursor.scope != scope
            or type(cursor.generation) is not int
            or type(cursor.position) is not int
            or not 1 <= cursor.position <= 2**63 - 1
        ):
            raise LibraryError("invalid_page_cursor")
        _identity(cursor.identity)
        if cursor.generation != records.generation:
            raise LibraryError("stale_page")
    condition, visibility_parameters = visibility or ("1", ())
    sql = (
        "WITH candidates AS (SELECT id,name,revision,category_id,rank,name_key,0 AS original,deleted_category_name AS archived_category,captured_utc,deleted_utc "
        f"FROM items WHERE trashed=? AND ({condition})"
        " UNION ALL SELECT o.id,a.name,o.revision,o.category_id,o.rank,a.name_key,1,NULL,NULL,"
        "(SELECT deleted_utc FROM catalog_deletions WHERE id=o.id) FROM catalog_overlays o "
        "JOIN catalog_assets a ON a.id=o.id WHERE o.hidden=? AND o.purged=0) "
        "SELECT CASE WHEN length(id)=36 THEN id END, "
        "CASE WHEN length(CAST(name AS BLOB))<=320 THEN name END,revision,"
        "CASE WHEN length(category_id)=36 THEN category_id END,"
        + (time_key("deleted_utc") if recent else "rank")
        + " AS sort_key,"
        "CASE WHEN length(name_key)<=640 THEN name_key END,original"
    )
    if include_details:
        category_name = "COALESCE(archived_category,(SELECT name FROM categories WHERE id=candidates.category_id))"
        sql += f",CASE WHEN length(CAST({category_name} AS BLOB))<=320 THEN {category_name} END,CASE WHEN length(deleted_utc)<=40 THEN deleted_utc END,CASE WHEN length(captured_utc)<=40 THEN captured_utc END"
    if recent:
        sql += ",rank"
    sql += " FROM candidates WHERE 1=1"
    parameters = [int(trashed), *visibility_parameters, int(trashed)]
    if category_id is not None:
        sql += " AND category_id=?"
        parameters.append(category_id)
    if cursor is not None:
        sql += (
            " AND sort_key>=? AND (sort_key>? OR (sort_key=? AND id<?))"
            if backwards
            else " AND sort_key<=? AND (sort_key<? OR (sort_key=? AND id>?))"
        )
        parameters.extend((cursor.position, cursor.position, cursor.position, cursor.identity))
    sql += (
        " ORDER BY sort_key ASC,id DESC LIMIT ?"
        if backwards
        else " ORDER BY sort_key DESC,id LIMIT ?"
    )
    parameters.append(limit + 1)
    rows = connection.execute(sql, parameters).fetchall()
    selected = rows[:limit]
    if backwards:
        selected.reverse()
    entries = []
    try:
        for row in selected:
            identity, name, revision, category, sort_key, key, original = row[:7]
            rank = row[-1] if recent else sort_key
            if (
                normalize_name(name) != name
                or key != comparison_key(name).encode("utf-8")
                or type(revision) is not int
                or revision < 1
                or type(sort_key) is not int
                or not 1 <= sort_key <= 2**63 - 1
                or type(rank) is not int
                or not 1 <= rank <= 2**63 - 1
                or original not in (0, 1)
            ):
                raise ValueError()
            if include_details and normalize_name(row[7]) != row[7]:
                raise ValueError()
            if include_details and row[8] is not None:
                _timestamp(row[8])
            if include_details and row[9] is not None:
                _timestamp(row[9])
            entries.append(
                CatalogSummary(
                    _identity(identity),
                    name,
                    revision,
                    _identity(category),
                    bool(original),
                    captured_utc=row[9] if include_details else None,
                    category_name=row[7] if include_details else None,
                    deleted_utc=row[8] if include_details else None,
                    catalog_rank=rank if recent else None,
                )
            )
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None
    continuation = None
    previous = None
    if selected and (cursor is not None if backwards else len(rows) > limit):
        last = selected[-1]
        continuation = library_pages.PageCursor(
            collection, records.generation, scope, last[4], last[0]
        )
    if selected and (len(rows) > limit if backwards else cursor is not None):
        first = selected[0]
        previous = library_pages.PageCursor(
            collection, records.generation, scope, first[4], first[0]
        )
    return CatalogPage(records.generation, tuple(entries), continuation, previous)


def active_category_counts(catalog, visibility, *, include_originals=True):
    """Capture active Board counts in the caller's verified Library transaction."""
    catalog.guard()
    connection = catalog.connection
    identities = connection.execute(
        "SELECT id FROM categories WHERE active=1 LIMIT 2049"
    ).fetchall()
    if len(identities) > 2048:
        raise LibraryError("operation_too_large")
    condition, parameters = visibility
    counts = dict(
        connection.execute(
            f"SELECT category_id,count(*) FROM items WHERE trashed=0 AND ({condition}) "
            "GROUP BY category_id",
            parameters,
        )
    )
    if include_originals:
        for category, count in connection.execute(
            "SELECT category_id,count(*) FROM catalog_overlays WHERE purged=0 AND hidden=0 "
            "GROUP BY category_id"
        ):
            counts[category] = counts.get(category, 0) + count
    return dict(
        active=str(sum(counts.values())),
        saved_active=str(counts.get(SAVED_CATEGORY_ID, 0)),
        entries={identity: str(counts.get(identity, 0)) for (identity,) in identities},
    )


def categories(
    catalog,
    *,
    limit=32,
    cursor=None,
    include_counts=False,
    users_only=False,
    visibility=None,
    show_deleted_originals=True,
):
    catalog.guard()
    if type(users_only) is not bool:
        raise LibraryError("invalid_page")
    scope = ("catalog-user-categories" if users_only else "catalog-categories", None, False)
    if cursor is not None:
        if type(cursor) is not library_pages.PageCursor or cursor.scope != scope:
            raise LibraryError("invalid_page_cursor")
        cursor = replace(cursor, scope=("categories", None, False))
    page = library_pages.page(
        catalog.records,
        categories=True,
        limit=limit,
        cursor=cursor,
        include_counts=include_counts,
        visibility=visibility,
    )
    continuation = replace(page.next_cursor, scope=scope) if page.next_cursor else None
    if not include_counts or users_only:
        return replace(page, next_cursor=continuation)

    # The number of groups is bounded by the installed catalog size, not
    # the number of user Boards or categories in the collection.
    sql = "SELECT category_id,hidden,count(*) FROM catalog_overlays WHERE purged=0"
    if not show_deleted_originals or not catalog.has_mutable_originals:
        sql += " AND hidden=0"
    overlays = {
        (category, hidden): count
        for category, hidden, count in catalog.connection.execute(
            sql + " GROUP BY category_id,hidden"
        )
    }
    entries = tuple(
        replace(
            entry,
            active_count=entry.active_count + overlays.get((entry.id, 0), 0),
            deleted_count=entry.deleted_count + overlays.get((entry.id, 1), 0),
        )
        for entry in page.entries
    )
    combined = library_pages.LibraryCounts(
        page.counts.active
        + sum(count for (_category, hidden), count in overlays.items() if not hidden),
        page.counts.deleted
        + sum(count for (_category, hidden), count in overlays.items() if hidden),
        page.counts.saved_active + overlays.get((SAVED_CATEGORY_ID, 0), 0),
        page.counts.saved_deleted + overlays.get((SAVED_CATEGORY_ID, 1), 0),
    )
    return replace(page, entries=entries, next_cursor=continuation, counts=combined)
