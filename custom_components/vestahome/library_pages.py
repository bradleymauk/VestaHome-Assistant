"""Generation-fenced keyset pages of bounded metadata, never board payloads."""

from dataclasses import dataclass

from .domain._library_names import SAVED_CATEGORY_ID
from .domain.library import LibraryError, _identity
from .domain.library_names import comparison_key, normalize_name
from .library_database import LibraryStorageError
from .library_recent import time_key
from .library_records import _timestamp

PAGE_SIZE = 64
# Reject oversized corrupt metadata before returning it to Python. At most 65
# rows have bounded names/keys and UUIDs; board payloads are never selected.
METADATA_COLUMNS = (
    "CASE WHEN length(id)=36 THEN id END, "
    "CASE WHEN length(CAST(name AS BLOB))<=320 THEN name END, revision, "
)
NAME_KEY_COLUMN = "CASE WHEN length(name_key)<=640 THEN name_key END"


@dataclass(frozen=True, slots=True, repr=False)
class PageCursor:
    """Opaque adapter-local continuation bound to one collection/query generation."""

    collection_id: str
    generation: int
    scope: tuple
    position: int
    identity: str


@dataclass(frozen=True, slots=True, repr=False)
class LibrarySummary:
    """Minimal display metadata; retrieve the board separately by identity."""

    id: str
    name: str
    revision: int
    category_id: str | None = None
    active_count: int | None = None
    deleted_count: int | None = None
    captured_utc: str | None = None
    category_name: str | None = None
    deleted_utc: str | None = None
    catalog_rank: int | None = None
    is_original: bool = False


@dataclass(frozen=True, slots=True, repr=False)
class LibraryCounts:
    """Indexed lifecycle counts read in the category page's snapshot transaction."""

    active: int
    deleted: int
    saved_active: int
    saved_deleted: int


@dataclass(frozen=True, slots=True, repr=False)
class LibraryPage:
    """At most 64 summaries (bounded names/UUIDs); no all-records interface."""

    generation: int
    entries: tuple[LibrarySummary, ...]
    next_cursor: PageCursor | None
    counts: LibraryCounts | None = None
    previous_cursor: PageCursor | None = None


def board_page_scope(
    product, users_only, *, categories=False, category_id=None, trashed=False, recent=False
):
    """Bind wire and SQL anchors to the same logical query, independent of query plan."""
    prefix = "catalog-user-" if users_only else "catalog-"
    kind = "categories" if categories else "items-recent" if recent else "items"
    return (prefix + kind, category_id, trashed, product)


def check_page_cursor(cursor, collection, generation, scope, *, categories=False):
    """Admit Board cursors before either the user or combined SQL query."""
    if cursor is None:
        return
    if (
        type(cursor) is not PageCursor
        or cursor.collection_id != collection
        or cursor.scope != scope
        or type(cursor.generation) is not int
        or type(cursor.position) is not int
        or not (0 if categories else 1) <= cursor.position <= 2**63 - 1
    ):
        raise LibraryError("invalid_page_cursor")
    _identity(cursor.identity)
    if cursor.generation != generation:
        raise LibraryError("stale_page")


def page_window(rows, collection, generation, scope, limit, cursor, *, backwards, categories=False):
    """Both SQL plans put identity first and the seek position in column five."""
    selected = rows[:limit]
    if backwards:
        selected.reverse()
    continuation = previous = None
    if selected and (cursor is not None if backwards else len(rows) > limit):
        last = selected[-1]
        continuation = PageCursor(collection, generation, scope, last[4], last[0])
    if not categories and selected and (len(rows) > limit if backwards else cursor is not None):
        first = selected[0]
        previous = PageCursor(collection, generation, scope, first[4], first[0])
    return selected, continuation, previous


def item_page_tail(cursor, limit, *, backwards):
    """Continue the rank/time key and identity order shared by the Board SQL plans."""
    seek = ""
    args = ()
    if cursor is not None:
        seek = (
            " AND sort_key>=? AND (sort_key>? OR (sort_key=? AND id<?))"
            if backwards
            else " AND sort_key<=? AND (sort_key<? OR (sort_key=? AND id>?))"
        )
        args = (cursor.position, cursor.position, cursor.position, cursor.identity)
    order = " ORDER BY sort_key ASC,id DESC" if backwards else " ORDER BY sort_key DESC,id"
    return seek + order + " LIMIT ?", (*args, limit + 1)


def board_visibility(visibility=None, *, product=None):
    """Extend an admitted Board visibility predicate with an exact product scope."""
    condition, parameters = visibility or ("1", ())
    if product is not None:
        if product not in ("Flagship", "Note"):
            raise LibraryError("invalid_product")
        return f"({condition}) AND device_type=?", (*parameters, product)
    return condition, parameters


def originals_visible(catalog, *, deleted=False, show_deleted_originals=False):
    """Match the eligible original candidates in pages, counts and position reads."""
    if catalog.records.product_scope == "Note" and not catalog.note_color_field:
        return False
    return not deleted or (show_deleted_originals and catalog.has_mutable_originals)


def page(
    catalog,
    *,
    users_only,
    categories=False,
    category_id=None,
    trashed=False,
    limit=32,
    cursor=None,
    include_counts=False,
    include_details=False,
    backwards=False,
    recent=False,
    visibility=None,
    show_deleted_originals=False,
):
    catalog.guard()
    records = catalog.records
    if type(users_only) is not bool:
        raise LibraryError("invalid_page")
    if type(recent) is not bool or (recent and categories):
        raise LibraryError("invalid_page")
    if type(backwards) is not bool or (backwards and categories):
        raise LibraryError("invalid_page")
    if type(include_details) is not bool or (include_details and categories):
        raise LibraryError("invalid_page")
    if type(include_counts) is not bool or (include_counts and not categories):
        raise LibraryError("invalid_page")
    if type(limit) is not int or not 1 <= limit <= PAGE_SIZE or type(trashed) is not bool:
        raise LibraryError("invalid_page")
    if category_id is not None:
        category_id = _identity(category_id)
        records.category_state(category_id)
    scope = board_page_scope(
        records.product_scope,
        users_only,
        categories=categories,
        category_id=category_id,
        trashed=trashed,
        recent=recent,
    )
    condition, visibility_parameters = board_visibility(visibility, product=records.product_scope)
    collection = records.connection.execute(
        "SELECT collection_id FROM collection WHERE singleton=1"
    ).fetchone()[0]
    check_page_cursor(cursor, collection, records.generation, scope, categories=categories)
    if categories:
        count_columns = (
            f", (SELECT count(*) FROM items WHERE category_id=categories.id AND trashed=0 AND ({condition})),"
            f" (SELECT count(*) FROM items WHERE category_id=categories.id AND trashed=1 AND ({condition}))"
            if include_counts
            else ""
        )
        sql = f"SELECT {METADATA_COLUMNS}NULL,position,{NAME_KEY_COLUMN}{count_columns} FROM categories WHERE active=1"
        parameters = list(visibility_parameters * 2) if include_counts else []
        if cursor is not None:
            sql += " AND position>=? AND (position>? OR (position=? AND id>?))"
            parameters.extend((cursor.position, cursor.position, cursor.position, cursor.identity))
        sql += " ORDER BY position,id LIMIT ?"
        parameters.append(limit + 1)
    else:
        # Keep Saved reads on the indexed items source. Only mixed pages add
        # original candidates, with the same bounded projection and seek order.
        parameters = [int(trashed), *visibility_parameters]
        source, original_column = f"items WHERE trashed=? AND ({condition})", "0"
        if not users_only and originals_visible(
            catalog, deleted=trashed, show_deleted_originals=show_deleted_originals
        ):
            source = (
                "(SELECT id,name,revision,category_id,rank,name_key,0 AS original,"
                f"deleted_category_name,captured_utc,deleted_utc FROM {source}"
                " UNION ALL SELECT o.id,a.name,o.revision,o.category_id,o.rank,a.name_key,1,NULL,NULL,"
                "(SELECT deleted_utc FROM catalog_deletions WHERE id=o.id) FROM catalog_overlays o "
                "JOIN catalog_assets a ON a.id=o.id WHERE o.hidden=? AND o.purged=0) AS items WHERE 1=1"
            )
            original_column = "original"
            parameters.append(int(trashed))
        category_name = (
            "COALESCE(deleted_category_name,(SELECT name FROM categories WHERE id=items.category_id))"
            if trashed
            else "(SELECT name FROM categories WHERE id=items.category_id AND active=1)"
        )
        details = (
            ", CASE WHEN length(CAST(captured_utc AS BLOB))<=40 THEN captured_utc END,"
            f" CASE WHEN length(CAST({category_name} AS BLOB))<=320 THEN {category_name} END,"
            " (SELECT CASE WHEN length(name_key)<=640 THEN name_key END"
            " FROM categories WHERE id=items.category_id AND active=1),"
            " CASE WHEN length(deleted_utc)<=40 THEN deleted_utc END"
            if include_details
            else ""
        )
        order = time_key("deleted_utc" if trashed else "captured_utc") if recent else "rank"
        rank_column = ", rank" if recent else ""
        sql = (
            f"SELECT {METADATA_COLUMNS}"
            "CASE WHEN length(category_id)=36 THEN category_id END,"
            f"{order} AS sort_key,{NAME_KEY_COLUMN},{original_column}{details}{rank_column} "
            f"FROM {source}"
        )
        if category_id is not None:
            sql += " AND category_id=?"
            parameters.append(category_id)
        tail, tail_parameters = item_page_tail(cursor, limit, backwards=backwards)
        sql += tail
        parameters.extend(tail_parameters)
    rows = records.connection.execute(sql, parameters).fetchall()
    selected, continuation, previous = page_window(
        rows,
        collection,
        records.generation,
        scope,
        limit,
        cursor,
        backwards=backwards,
        categories=categories,
    )
    entries = []
    try:
        for row in selected:
            identity, name, revision, category, position, key = row[:6]
            original = not categories and row[6] == 1
            if not categories and category is None:
                raise ValueError()
            if normalize_name(name) != name or key != comparison_key(name).encode("utf-8"):
                raise ValueError()
            if (
                type(revision) is not int
                or revision < 1
                or type(position) is not int
                or not (0 if categories else 1) <= position <= 2**63 - 1
            ):
                raise ValueError()
            rank = row[-1] if recent else None
            if recent and (type(rank) is not int or not 1 <= rank <= 2**63 - 1):
                raise ValueError()
            if include_details:
                if not original:
                    _timestamp(row[7])
                if trashed and (not original or row[10] is not None):
                    _timestamp(row[10])
                if normalize_name(row[8]) != row[8] or (
                    not trashed and comparison_key(row[8]).encode("utf-8") != row[9]
                ):
                    raise ValueError()
            entries.append(
                LibrarySummary(
                    _identity(identity),
                    name,
                    revision,
                    _identity(category) if category is not None else None,
                    row[6] if include_counts else None,
                    row[7] if include_counts else None,
                    row[7] if include_details else None,
                    row[8] if include_details else None,
                    row[10] if include_details else None,
                    rank if not users_only else None,
                    original,
                )
            )
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None
    counts = None
    if include_counts:
        # Covering lifecycle/category indexes; never read or decode payloads.
        totals = records.connection.execute(
            f"SELECT (SELECT count(*) FROM items WHERE trashed=0 AND ({condition})),"
            f" (SELECT count(*) FROM items WHERE trashed=1 AND ({condition})),"
            f" (SELECT count(*) FROM items WHERE category_id=? AND trashed=0 AND ({condition})),"
            f" (SELECT count(*) FROM items WHERE category_id=? AND trashed=1 AND ({condition}))",
            (
                *visibility_parameters,
                *visibility_parameters,
                SAVED_CATEGORY_ID,
                *visibility_parameters,
                SAVED_CATEGORY_ID,
                *visibility_parameters,
            ),
        ).fetchone()
        counts = LibraryCounts(*totals)
    return LibraryPage(records.generation, tuple(entries), continuation, counts, previous)
