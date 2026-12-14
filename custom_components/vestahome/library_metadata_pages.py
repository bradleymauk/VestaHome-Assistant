"""Shared authority/query cursor admission and byte-bounded metadata projection."""

import hashlib
import json

from . import library_wire as wire
from .domain.library import LibraryError

PAGE_BYTES = 192 * 1024 - 4096


def query_scope(access, request):
    values = [
        access.actor.digest.hex(),
        access.revision,
        request["op"],
        request.get("trashed"),
        request.get("match_all"),
        request.get("category_id"),
        [tag.key for tag in request["tags"].tags] if "tags" in request else [],
    ]
    if request["op"] == "rotation_category_counts":
        values.append(request.get("product", "Flagship"))
    if request.get("sort") == "recent":
        values.extend(("recent", request.get("product", "Flagship")))
    return hashlib.sha256(
        json.dumps(values, ensure_ascii=True, separators=(",", ":")).encode()
    ).hexdigest()


def check_cursor(cursor, collection, generation, scope, error):
    if cursor is None:
        return
    wire.fields(cursor, {"collection", "generation", "scope", "last"})
    if (
        cursor["collection"] != collection
        or wire.counter(cursor["generation"]) != generation
        or cursor["scope"] != scope
        or type(cursor["last"]) is not str
    ):
        raise LibraryError(error)


def bounded_page(rows, project, limit, *, page_bytes=PAGE_BYTES):
    """Keep complete items; reserve space for envelope/cursor and continue from the last returned key."""
    entries, size = [], 0
    for row in rows:
        if len(entries) == limit:
            return entries, True
        item = project(row)
        length = len(json.dumps(item, ensure_ascii=True, separators=(",", ":")).encode())
        if size + length > page_bytes:
            if not entries:
                raise LibraryError("metadata_response_too_large")
            return entries, True
        entries.append(item)
        size += length
    return entries, False
