"""Bounded combined or user-only metadata pages; no payload reads or wire API."""

from dataclasses import replace

from . import library_pages
from .domain._library_names import SAVED_CATEGORY_ID
from .domain.library import LibraryError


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
    if (
        include_details and not (users_only or trashed or catalog.records.product_scope == "Note")
    ) or (recent and not (users_only or trashed)):
        raise LibraryError("invalid_page")
    return library_pages.page(
        catalog,
        users_only=users_only,
        category_id=category_id,
        trashed=trashed,
        limit=limit,
        cursor=cursor,
        include_details=include_details,
        backwards=backwards,
        recent=recent,
        visibility=visibility,
        show_deleted_originals=show_deleted_originals,
    )


def active_category_counts(catalog, visibility, *, include_originals=True, product=None):
    """Capture active Board counts in the caller's verified Library transaction."""
    catalog.guard()
    connection = catalog.connection
    identities = connection.execute(
        "SELECT id FROM categories WHERE active=1 LIMIT 2049"
    ).fetchall()
    if len(identities) > 2048:
        raise LibraryError("operation_too_large")
    condition, parameters = library_pages.board_visibility(visibility, product=product)
    counts = dict(
        connection.execute(
            f"SELECT category_id,count(*) FROM items WHERE trashed=0 AND ({condition}) "
            "GROUP BY category_id",
            parameters,
        )
    )
    if include_originals and library_pages.originals_visible(catalog):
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
    page = library_pages.page(
        catalog,
        categories=True,
        users_only=users_only,
        limit=limit,
        cursor=cursor,
        include_counts=include_counts,
        visibility=visibility,
    )
    if not include_counts or users_only or not library_pages.originals_visible(catalog):
        return page

    # The number of groups is bounded by the installed catalog size, not
    # the number of user Boards or categories in the collection.
    sql = "SELECT category_id,hidden,count(*) FROM catalog_overlays WHERE purged=0"
    if not library_pages.originals_visible(
        catalog, deleted=True, show_deleted_originals=show_deleted_originals
    ):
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
    return replace(page, entries=entries, counts=combined)
