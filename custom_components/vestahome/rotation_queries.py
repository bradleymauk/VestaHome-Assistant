"""Bounded saved-rotation metadata and explicit content reads under current authority."""

from . import library_wire as wire
from . import rotation_metadata as metadata
from . import rotation_records as records
from .domain import rotation_json
from .domain.connected_access import COLOR_FIELD
from .domain.connected_ownership import Ownership
from .domain.hashtags import HashtagSet, can_edit, can_view
from .domain.library import LibraryError, _identity
from .domain.rotation_sources import blank_source
from .library_database import LibraryStorageError
from .library_metadata_pages import PAGE_BYTES, bounded_page, check_cursor, query_scope
from .library_tag_filter import tag_filter

ROTATION_BATCH_SIZE = 20
ROTATION_READ_OPERATIONS = frozenset(
    {
        "rotation_blank_source",
        "rotation_get_batch",
        "rotation_metadata_batch",
        "rotation_get",
        "rotation_metadata",
        "rotation_items",
        "rotation_tags",
        "rotation_categories",
    }
)


def parse(value):
    op = value["op"]
    required = {"version", "op", "collection"}
    if "product" in value:
        required.add("product")
        if value["product"] not in ("Flagship", "Note"):
            raise LibraryError("invalid_library_request")
    if op == "rotation_blank_source":
        pass
    elif op in {"rotation_get_batch", "rotation_metadata_batch"}:
        required |= {"identities", "generation"}
    elif op in {"rotation_get", "rotation_metadata"}:
        required.add("identity")
        if op == "rotation_get" and "preview_revision" in value:
            required |= {"preview_revision", "policy_revision"}
    elif op in {"rotation_items", "rotation_tags", "rotation_categories"}:
        required |= {"limit", "cursor"}
        if op != "rotation_categories":
            # Optional only while the unreleased rotation carrier is being built.
            # Explicitly capture the default so cursors always bind lifecycle.
            if "trashed" in value:
                required.add("trashed")
        if op == "rotation_items":
            required |= {"tags", "match_all"}
            if "category_id" in value:
                required.add("category_id")
            if "observation_policy_revision" in value:
                required.add("observation_policy_revision")
    else:
        raise LibraryError("invalid_operation")
    if op in {"rotation_get", "rotation_get_batch"} and "presentation" in value:
        required.add("presentation")
        if type(value["presentation"]) is not bool:
            raise LibraryError("invalid_library_request")
    wire.fields(value, required)
    result = dict(op=op, collection=_identity(value["collection"]))
    if "product" in required:
        result["product"] = value["product"]
    if "presentation" in required:
        result["presentation"] = value["presentation"]
    if "preview_revision" in required:
        result["preview_revision"] = wire.counter(value["preview_revision"], positive=True)
        result["policy_revision"] = wire.counter(value["policy_revision"])
    if op in {"rotation_get_batch", "rotation_metadata_batch"}:
        identities = value["identities"]
        minimum = 1 if op == "rotation_metadata_batch" else 2
        if type(identities) is not list or not minimum <= len(identities) <= ROTATION_BATCH_SIZE:
            raise LibraryError("invalid_library_request")
        result["identities"] = tuple(_identity(identity) for identity in identities)
        if len(set(result["identities"])) != len(identities):
            raise LibraryError("invalid_library_request")
        result["generation"] = wire.counter(value["generation"])
    if op in {"rotation_items", "rotation_tags"}:
        if type(value.get("trashed", False)) is not bool:
            raise LibraryError("invalid_library_request")
        result["trashed"] = value.get("trashed", False)
    if "identity" in required:
        result["identity"] = _identity(value["identity"])
    if "category_id" in required:
        result["category_id"] = _identity(value["category_id"])
    if "limit" in required:
        if type(value["limit"]) is not int or not 1 <= value["limit"] <= 256:
            raise LibraryError("invalid_library_request")
        result.update(limit=value["limit"], cursor=value["cursor"])
    if op == "rotation_items":
        if type(value["match_all"]) is not bool:
            raise LibraryError("invalid_library_request")
        result.update(tags=HashtagSet(value["tags"]), match_all=value["match_all"])
    if "observation_policy_revision" in required:
        if value["cursor"] is not None:
            raise LibraryError("invalid_library_request")
        result["observation_policy_revision"] = wire.counter(value["observation_policy_revision"])
    return result


def _item(
    catalog, access, identity, *, product="Flagship", content=False, presentation=False, cache=None
):
    value = records.read(catalog.records, identity, product=product)
    creator, lineage = catalog.connection.execute(
        "SELECT creator,lineage FROM rotations WHERE id=?", (identity,)
    ).fetchone()
    ownership = Ownership(access.owner(value.owner_group), creator, value.private, lineage)
    if not can_view(access.principal, ownership, deleted=value.deleted):
        raise LibraryError("connected_unauthorized")
    result = dict(
        id=value.id,
        name=value.name,
        category_id=value.category_id,
        revision=str(value.revision),
        tags=list(value.tags.display),
        private=value.private,
        ownership=ownership.as_data(),
        created_utc=value.created_utc,
        available=not value.deleted
        and value.definition.can_admit
        and not (access.principal.controller and value.private),
        can_edit=can_edit(access.principal, ownership, deleted=value.deleted),
        trashed=value.deleted,
        deleted_utc=value.deleted_utc,
        kind="rotation",
        **metadata.native_recovery(access, ownership, value.deleted),
    )
    if content:
        result["definition"] = rotation_json.to_data(value.definition)
        if presentation:
            from .rotation_occurrences import project

            result["occurrences"] = project(
                catalog, access, value.definition, cache if cache is not None else {}
            )
    return result


def query(catalog, access, request, *, page_bytes=PAGE_BYTES):
    collection = catalog.connection.execute("SELECT collection_id FROM collection").fetchone()[0]
    product = request.get("product", "Flagship")
    if request["collection"] != collection:
        raise LibraryError("connected_library_changed")
    if request["op"] == "rotation_blank_source":
        return blank_source_projection(catalog, product=product)
    if "observation_policy_revision" in request:
        return _observation(catalog, access, request, page_bytes)
    if request["op"] == "rotation_get":
        if "preview_revision" in request:
            return _preview(catalog, access, request)
        return _item(
            catalog,
            access,
            request["identity"],
            product=product,
            content=True,
            presentation=request.get("presentation", False),
        )
    if request["op"] == "rotation_get_batch":
        generation = catalog.records.generation
        if generation != request["generation"]:
            return dict(generation=str(generation), entries=[])
        try:
            cache = {}
            rows, _ = bounded_page(
                request["identities"],
                lambda identity: _item(
                    catalog,
                    access,
                    identity,
                    product=product,
                    content=True,
                    presentation=request.get("presentation", False),
                    cache=cache,
                ),
                ROTATION_BATCH_SIZE,
                page_bytes=112 * 1024,
            )
        except LibraryError as error:
            if str(error) != "metadata_response_too_large":
                raise
            rows = []
        return dict(generation=str(generation), entries=rows)
    if request["op"] == "rotation_metadata":
        return metadata.read(catalog, access, request["identity"], product=product)
    if request["op"] == "rotation_metadata_batch":
        generation = catalog.records.generation
        entries = (
            metadata.move_checks(catalog, access, request["identities"], product=product)
            if generation == request["generation"]
            else []
        )
        return dict(generation=str(generation), entries=entries)
    generation = catalog.records.generation
    scope, cursor = query_scope(access, request), request["cursor"]
    check_cursor(cursor, collection, generation, scope, "stale_rotation_cursor")
    last = cursor["last"] if cursor else ""
    if request["op"] == "rotation_categories":
        rows = catalog.connection.execute(
            "SELECT id,name,parent_id,revision FROM rotation_categories WHERE id>? ORDER BY id LIMIT ?",
            (last, request["limit"] + 1),
        ).fetchall()
        entries, more = bounded_page(
            rows,
            lambda row: dict(id=row[0], name=row[1], parent=row[2], revision=str(row[3])),
            request["limit"],
            page_bytes=page_bytes,
        )
    else:
        entries, more = _page(catalog, access, request, last, page_bytes)
    return dict(
        format=1,
        generation=str(generation),
        entries=entries,
        next=dict(
            collection=collection,
            generation=str(generation),
            scope=scope,
            last=entries[-1]["key" if request["op"] == "rotation_tags" else "id"],
        )
        if more
        else None,
    )


def _observation(catalog, access, request, page_bytes):
    if request["observation_policy_revision"] != access.revision:
        raise LibraryError("connected_unauthorized")
    rows = query(
        catalog,
        access,
        {key: value for key, value in request.items() if key != "observation_policy_revision"},
        page_bytes=min(page_bytes, 128 * 1024),
    )
    categories = query(
        catalog,
        access,
        dict(op="rotation_categories", collection=request["collection"], limit=256, cursor=None),
        page_bytes=48 * 1024,
    )
    return rows | dict(categories=categories, observation_policy_revision=str(access.revision))


def _preview(catalog, access, request):
    if request["policy_revision"] != access.revision:
        raise LibraryError("connected_unauthorized")
    identity = request["identity"]
    product = request.get("product", "Flagship")
    revision = catalog.connection.execute(
        "SELECT revision FROM rotations r WHERE id=? AND " + records.PRODUCT_SQL + "=?",
        (identity, product),
    ).fetchone()
    entry = None
    if revision == (request["preview_revision"],):
        entry = _item(
            catalog,
            access,
            identity,
            product=product,
            content=True,
            presentation=request.get("presentation", False),
        )
    return dict(policy_revision=str(access.revision), entry=entry)


def blank_source_projection(catalog, *, product="Flagship"):
    return blank_source(product) | dict(
        generation=str(catalog.records.generation),
        excluded_source=_excluded_source(catalog) if product == "Flagship" else None,
    )


def _excluded_source(catalog):
    """Point-read active Color Field placement without any board payload read."""
    row = catalog.connection.execute(
        "SELECT category_id,revision,hidden,purged,replacement_id FROM catalog_overlays WHERE id=?",
        (COLOR_FIELD,),
    ).fetchone()
    if row is None:
        raise LibraryStorageError("invalid_library_store")
    category, revision, hidden, purged, replacement = row
    if revision < 1 or hidden not in (0, 1) or purged not in (0, 1) or purged > hidden:
        raise LibraryStorageError("invalid_library_store")
    if hidden:
        return None
    if replacement is not None or not catalog.records.category_state(_identity(category))[2]:
        raise LibraryStorageError("invalid_library_store")
    return dict(id=COLOR_FIELD, category_id=category)


def _page(catalog, access, request, last, page_bytes):
    groups = access.owners(access.principal.group) if access.principal.group else ()
    clause = ("1" if access.principal.controller else "r.private=0") + (
        " OR r.owner_group IN (" + ",".join("?" for _ in groups) + ")" if groups else ""
    )
    clause, parameters = "(" + clause + ")", list(groups)
    clause += " AND r.deleted=? AND " + records.PRODUCT_SQL + "=?"
    parameters.extend((int(request["trashed"]), request.get("product", "Flagship")))
    if "category_id" in request:
        clause += " AND r.category_id=?"
        parameters.append(request["category_id"])
    if request["trashed"] and not (access.principal.controller or access.principal.role == "Admin"):
        clause += (
            " AND (" + " OR ".join("r.owner_group IS ?" for _ in groups) + ")"
            if groups
            else " AND 0"
        )
        parameters.extend(groups)
    if request["op"] == "rotation_items" and request["tags"].tags:
        predicate, values = tag_filter(request["tags"], request["match_all"], rotation=True)
        clause += predicate
        parameters += values
    if request["op"] == "rotation_tags":
        rows = catalog.connection.execute(
            "SELECT k.tag_key,MIN(k.display),COUNT(*) FROM rotation_tag_keys k JOIN rotations r ON r.id=k.rotation_id WHERE "
            + clause
            + " AND k.tag_key>? GROUP BY k.tag_key ORDER BY k.tag_key LIMIT ?",
            (*parameters, last, request["limit"] + 1),
        ).fetchall()
        return bounded_page(
            rows, lambda row: dict(key=row[0], display=row[1], count=str(row[2])), request["limit"]
        )
    rows = catalog.connection.execute(
        "SELECT "
        + metadata.COLUMNS
        + " FROM rotations r WHERE "
        + clause
        + " AND r.id>? ORDER BY r.id LIMIT ?",
        (*parameters, last, request["limit"] + 1),
    ).fetchall()
    return bounded_page(
        rows, lambda row: metadata.project(access, row), request["limit"], page_bytes=page_bytes
    )
