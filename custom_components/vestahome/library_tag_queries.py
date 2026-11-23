"""Versioned exact-tag queries on the existing connected Library transaction."""

from . import library_item_metadata as metadata
from . import library_wire as wire
from .domain.hashtags import HashtagSet
from .domain.library import LibraryError, _identity
from .library_database import LibraryStorageError
from .library_metadata_pages import PAGE_BYTES, bounded_page, check_cursor, query_scope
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
    wire.fields(value, required)
    result = dict(op=op, collection=_identity(value["collection"]))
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


def _base(catalog, access, request):
    groups = access.owners(access.principal.group) if access.principal.group else ()
    private = " OR o.owner_group IN (" + ",".join("?" for _ in groups) + ")" if groups else ""
    clause = (
        ("i.trashed=? AND (1" if access.principal.controller else "i.trashed=? AND (o.private=0")
        + private
        + ") AND NOT EXISTS(SELECT 1 FROM catalog_overlays c WHERE c.replacement_id=i.id)"
    )
    parameters = [int(request["trashed"]), *groups]
    if request["trashed"] and not (access.principal.controller or access.principal.role == "Admin"):
        clause += (
            " AND o.owner_group IN (" + ",".join("?" for _ in groups) + ")" if groups else " AND 0"
        )
        parameters += groups
    if request["op"] == "metadata_items" and request["tags"].tags:
        predicate, values = tag_filter(request["tags"], request["match_all"])
        clause += predicate
        parameters += values
    return clause, parameters


def download_metadata(catalog, access, collection):
    """Capture fixed first pages under one admitted Library read transaction."""
    from .rotation_queries import query as rotation_query

    # Five pages leave room for separators, cursors and the gateway envelope.
    page_bytes = 32 * 1024
    page = dict(collection=collection, limit=64, cursor=None)
    items = dict(page, tags=HashtagSet([]), match_all=True)

    def boards(trashed):
        request = dict(items, op="metadata_items", trashed=trashed)
        return query(catalog, access, request, page_bytes=page_bytes)

    def rotations(trashed):
        request = dict(items, op="rotation_items", trashed=trashed)
        return rotation_query(catalog, access, request, page_bytes=page_bytes)

    return dict(
        format=1,
        capabilities=query(
            catalog, access, dict(op="metadata_capabilities", collection=collection)
        ),
        active_board_tags=boards(False),
        deleted_board_tags=boards(True),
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
    collection = connection.execute("SELECT collection_id FROM collection").fetchone()[0]
    if request["collection"] != collection:
        raise LibraryError("connected_library_changed")
    generation = catalog.records.generation
    if request["op"] == "metadata_capabilities":
        return dict(
            format=2,
            hashtags=1,
            rotations=1,
            maximum_tags=5,
            maximum_characters=64,
            normalization="unicode16-full-nonturkic-nfc-v1",
        )
    if request["op"] == "metadata_get":
        return metadata.read(catalog, access, request["identity"])
    scope = query_scope(access, request)
    cursor = request["cursor"]
    check_cursor(cursor, collection, generation, scope, "stale_tag_cursor")
    clause, parameters = _base(catalog, access, request)
    if request["op"] == "metadata_tags":
        return _distinct(
            catalog, request, clause, parameters, collection, generation, scope, cursor
        )
    last = _identity(cursor["last"]) if cursor else ""
    rows = connection.execute(
        "SELECT "
        + metadata.COLUMNS
        + metadata.JOINS
        + "WHERE "
        + clause
        + " AND i.id>? ORDER BY i.id LIMIT ?",
        (*parameters, last, request["limit"] + 1),
    ).fetchall()
    items, more = bounded_page(
        rows, lambda row: metadata.project(access, row), request["limit"], page_bytes=page_bytes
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
    rows = catalog.connection.execute(
        "SELECT k.tag_key,MIN(k.display),COUNT(*) FROM item_tag_keys k JOIN items i ON i.id=k.id "
        "JOIN item_ownership o ON o.id=i.id WHERE "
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
