"""Versioned exact-tag queries on the existing connected Library transaction."""

from . import library_item_metadata as metadata
from . import library_wire as wire
from .connected_library_projection import joined_item_visibility
from .domain.hashtags import MAXIMUM_TAGS, HashtagSet
from .domain.library import LibraryError, _identity
from .library_database import LibraryStorageError
from .library_metadata_pages import (
    PAGE_BYTES,
    bounded_page,
    check_cursor,
    collection_head,
    query_scope,
)
from .library_pages import board_visibility
from .library_tag_filter import tag_filter

OPERATIONS = frozenset({"metadata_capabilities", "metadata_get", "metadata_items", "metadata_tags"})


def parse(value):
    op = value["op"]
    required = {"version", "op", "collection"}
    if op == "metadata_get":
        required |= {"identity"}
    elif op in {"metadata_items", "metadata_tags"}:
        required |= {"trashed", "limit", "cursor"}
        if op == "metadata_items":
            required |= {"tags", "match_all"}
    elif op != "metadata_capabilities":
        raise LibraryError("invalid_operation")
    optional = {"product"} if op in {"metadata_get", "metadata_items", "metadata_tags"} else ()
    wire.fields(value, required, optional)
    result = dict(op=op, collection=_identity(value["collection"]))
    if "product" in value:
        if value["product"] not in ("Flagship", "Note", "All"):
            raise LibraryError("invalid_product")
        result["product"] = value["product"]
    if op == "metadata_get":
        result["identity"] = _identity(value["identity"])
    if op in {"metadata_items", "metadata_tags"}:
        if (
            type(value["trashed"]) is not bool
            or type(value["limit"]) is not int
            or not 1 <= value["limit"] <= 256
        ):
            raise LibraryError("invalid_library_request")
        result.update(trashed=value["trashed"], limit=value["limit"], cursor=value["cursor"])
    if op == "metadata_items":
        if type(value["match_all"]) is not bool:
            raise LibraryError("invalid_library_request")
        result.update(tags=HashtagSet(value["tags"]), match_all=value["match_all"])
    return result


def _base(access, request):
    product = request.get("product")
    visibility, owners = board_visibility(
        joined_item_visibility(access, items="i"), product=None if product == "All" else product
    )
    clause = (
        f"i.trashed=? AND ({visibility})"
        " AND NOT EXISTS(SELECT 1 FROM catalog_overlays c WHERE c.replacement_id=i.id)"
    )
    parameters = [int(request["trashed"]), *owners]
    if request["op"] == "metadata_items" and request["tags"].tags:
        predicate, values = tag_filter(request["tags"], request["match_all"])
        clause += predicate
        parameters += values
    return clause, parameters


def download_metadata(catalog, access, collection):
    """Capture fixed first pages under one admitted Library read transaction."""
    from .rotation_queries import query as rotation_query

    # Board tags arrive with exact Board details. Leave room for the gateway envelope.
    page_bytes = 32 * 1024
    page = dict(collection=collection, limit=64, cursor=None)
    items = dict(page, tags=HashtagSet([]), match_all=True)

    def rotations(trashed):
        request = dict(items, op="rotation_items", trashed=trashed)
        return rotation_query(catalog, access, request, page_bytes=page_bytes)

    return dict(
        format=2,
        capabilities=query(
            catalog, access, dict(op="metadata_capabilities", collection=collection)
        ),
        rotation_categories=rotation_query(
            catalog, access, dict(page, op="rotation_categories"), page_bytes=page_bytes
        ),
        active_rotations=rotations(False),
        deleted_rotations=rotations(True),
    )


def query(catalog, access, request, *, page_bytes=PAGE_BYTES):
    connection = catalog.connection
    if connection.execute(
        "SELECT version FROM library_metadata_schema WHERE singleton=1"
    ).fetchone() != (1,):
        raise LibraryStorageError("unsupported_library_metadata")
    collection, generation = collection_head(catalog, request["collection"])
    if request["op"] == "metadata_capabilities":
        return dict(
            format=2,
            hashtags=1,
            rotations=1,
            maximum_tags=MAXIMUM_TAGS,
            maximum_characters=64,
            normalization="unicode16-full-nonturkic-nfc-v1",
        )
    all_products = request.get("product") == "All"
    if request["op"] == "metadata_get":
        return metadata.read(catalog, access, request["identity"], all_products=all_products)
    scope = query_scope(access, request)
    cursor = request["cursor"]
    check_cursor(cursor, collection, generation, scope, "stale_tag_cursor")
    clause, parameters = _base(access, request)
    if request["op"] == "metadata_tags":
        return _distinct(
            catalog, request, clause, parameters, collection, generation, scope, cursor
        )
    last = _identity(cursor["last"]) if cursor else ""
    rows = connection.execute(
        "SELECT "
        + metadata.COLUMNS
        + metadata.joins(all_products)
        + "WHERE "
        + clause
        + " AND i.id>? ORDER BY i.id LIMIT ?",
        (*parameters, last, request["limit"] + 1),
    ).fetchall()
    items, more = bounded_page(
        rows,
        lambda row: metadata.project(
            access, row, product=None if all_products else catalog.records.product_scope
        ),
        request["limit"],
        page_bytes=page_bytes,
    )
    return dict(
        format=1,
        generation=str(generation),
        items=items,
        next=dict(
            collection=collection, generation=str(generation), scope=scope, last=items[-1]["id"]
        )
        if more
        else None,
    )


def _distinct(catalog, request, clause, parameters, collection, generation, scope, cursor):
    last = cursor["last"] if cursor else ""
    items, ownership = metadata.record_tables(request.get("product") == "All")
    rows = catalog.connection.execute(
        "SELECT k.tag_key,MIN(k.display),COUNT(*) FROM item_tag_keys k "
        f"JOIN {items} i ON i.id=k.id JOIN {ownership} o ON o.id=i.id WHERE "
        + clause
        + " AND k.tag_key>? GROUP BY k.tag_key ORDER BY k.tag_key LIMIT ?",
        (*parameters, last, request["limit"] + 1),
    ).fetchall()
    tags, more = bounded_page(
        rows, lambda row: dict(key=row[0], display=row[1], count=str(row[2])), request["limit"]
    )
    return dict(
        format=1,
        generation=str(generation),
        tags=tags,
        next=dict(
            collection=collection, generation=str(generation), scope=scope, last=tags[-1]["key"]
        )
        if more
        else None,
    )
