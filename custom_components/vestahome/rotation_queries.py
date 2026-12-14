"""Bounded saved-rotation metadata and explicit content reads under current authority."""

from datetime import UTC, datetime

from . import library_wire as wire
from . import rotation_metadata as metadata
from . import rotation_records as records
from .domain import rotation_json
from .domain.connected_access import COLOR_FIELD, Resource
from .domain.connected_ownership import Ownership
from .domain.hashtags import HashtagSet, can_edit, can_view
from .domain.library import LibraryError, _identity
from .domain.library_names import comparison_key, normalize_name
from .domain.rotation_sources import blank_source
from .domain.saved_rotation import _timestamp_key
from .library_database import LibraryStorageError
from .library_metadata_pages import PAGE_BYTES, bounded_page, check_cursor, query_scope
from .library_tag_filter import tag_filter

ROTATION_BATCH_SIZE = 20
ROTATION_READ_OPERATIONS = frozenset(
    {
        "rotation_blank_source",
        "rotation_find_name",
        "rotation_category_review",
        "rotation_category_counts",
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
    elif op == "rotation_find_name":
        required |= {"name", "editing", "revision", "generation", "policy_revision"}
    elif op == "rotation_category_review":
        required |= {"category_id", "generation", "policy_revision"}
        if "source" in value:
            required.add("source")
    elif op in {"rotation_get_batch", "rotation_metadata_batch"}:
        required |= {"identities", "generation"}
    elif op in {"rotation_get", "rotation_metadata"}:
        required.add("identity")
        if op == "rotation_get" and "preview_revision" in value:
            required |= {"preview_revision", "policy_revision"}
    elif op in {
        "rotation_items",
        "rotation_tags",
        "rotation_categories",
        "rotation_category_counts",
    }:
        required |= {"limit", "cursor"}
        if op in {"rotation_items", "rotation_tags"}:
            # Optional only while the unreleased rotation carrier is being built.
            # Explicitly capture the default so cursors always bind lifecycle.
            if "trashed" in value:
                required.add("trashed")
        if op == "rotation_category_counts" and "trashed" in value:
            required.add("trashed")
        if op == "rotation_items":
            required |= {"tags", "match_all"}
            if "category_id" in value:
                required.add("category_id")
            if "observation_policy_revision" in value:
                required.add("observation_policy_revision")
            if "sort" in value:
                required.add("sort")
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
    if op == "rotation_find_name":
        editing, revision = value["editing"], value["revision"]
        if (editing is None) != (revision is None):
            raise LibraryError("invalid_library_request")
        result.update(
            name=normalize_name(value["name"]),
            editing=_identity(editing) if editing is not None else None,
            revision=wire.counter(revision, positive=True) if revision is not None else None,
            generation=wire.counter(value["generation"]),
            policy_revision=wire.counter(value["policy_revision"]),
        )
    if op == "rotation_category_review":
        result.update(
            generation=wire.counter(value["generation"]),
            policy_revision=wire.counter(value["policy_revision"]),
        )
        if "source" in required:
            result["source"] = _identity(value["source"])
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
    if op in {"rotation_items", "rotation_tags"} or "trashed" in required:
        if type(value.get("trashed", False)) is not bool:
            raise LibraryError("invalid_library_request")
        result["trashed"] = value.get("trashed", False)
    if "sort" in required:
        if value["sort"] != "recent":
            raise LibraryError("invalid_library_request")
        result["sort"] = "recent"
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
    if request["op"] == "rotation_find_name":
        return _review_save_name(catalog, access, request, product)
    if request["op"] == "rotation_category_review":
        return _review_category(catalog, access, request, product)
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
    if request["op"] in {"rotation_categories", "rotation_category_counts"}:
        counts = request["op"] == "rotation_category_counts"
        count_field = "deleted_count" if request.get("trashed") else "active_count"
        columns = "c.id,c.name,c.parent_id,c.revision"
        parameters = []
        if counts:
            clause, parameters = _visible_scope(
                access, dict(trashed=request.get("trashed", False), product=product)
            )
            columns += (
                ",(SELECT COUNT(*) FROM rotations r WHERE " + clause + " AND r.category_id=c.id)"
            )
        rows = catalog.connection.execute(
            "SELECT " + columns + " FROM rotation_categories c WHERE c.id>? ORDER BY c.id LIMIT ?",
            (*parameters, last, request["limit"] + 1),
        ).fetchall()
        entries, more = bounded_page(
            rows,
            lambda row: (
                dict(id=row[0], name=row[1], parent=row[2], revision=str(row[3]))
                | ({count_field: row[4]} if counts else {})
            ),
            request["limit"],
            page_bytes=page_bytes,
        )
    else:
        entries, more = _page(catalog, access, request, last, page_bytes)
    boundary = (
        _recent_boundary(entries[-1], request["trashed"])
        if more and request.get("sort") == "recent"
        else None
    )
    return dict(
        format=1,
        generation=str(generation),
        entries=entries,
        next=dict(
            collection=collection,
            generation=str(generation),
            scope=scope,
            last=boundary or entries[-1]["key" if request["op"] == "rotation_tags" else "id"],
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
    category_request = dict(
        op="rotation_categories", collection=request["collection"], limit=256, cursor=None
    )
    if request.get("sort") == "recent" and (rows["next"] or request.get("category_id")):
        category_request.update(
            op="rotation_category_counts",
            product=request.get("product", "Flagship"),
            trashed=request["trashed"],
        )
    categories = query(
        catalog,
        access,
        category_request,
        page_bytes=48 * 1024,
    )
    return rows | dict(categories=categories, observation_policy_revision=str(access.revision))


def _preview(catalog, access, request):
    if request["policy_revision"] != access.revision:
        raise LibraryError("connected_unauthorized")
    identity = request["identity"]
    product = request.get("product", "Flagship")
    revision = catalog.connection.execute(
        "SELECT revision FROM rotations WHERE id=? AND product=?",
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


def _review_save_name(catalog, access, request, product):
    generation = catalog.records.generation
    if generation != request["generation"] or access.revision != request["policy_revision"]:
        raise LibraryError("connected_library_changed")
    connection = catalog.connection
    editing = request["editing"]
    owner = access.principal.group
    key = comparison_key(request["name"])
    reply = dict(
        generation=str(generation), policy_revision=str(access.revision), blocked=False, entry=None
    )
    if editing is None:
        if access.decision("Create", Resource("LibraryItem", owner)) != "Allowed":
            raise LibraryError("connected_unauthorized")
    else:
        row = connection.execute(
            "SELECT owner_group,private,revision,name_key FROM rotations "
            "WHERE id=? AND deleted=0 AND product=?",
            (editing, product),
        ).fetchone()
        if row is None:
            raise LibraryError("connected_unauthorized")
        group, private, revision, old_key = row
        owner = access.owner(group)
        if access.decision("Overwrite", Resource("LibraryItem", owner, bool(private))) == "Denied":
            raise LibraryError("connected_unauthorized")
        if revision != request["revision"]:
            raise LibraryError("stale_revision")
        if key.encode("utf-8") == old_key:
            return reply
    matches = records.find_active_name_matches(connection, access.owners(owner), key, editing)
    if not matches:
        return reply
    if len(matches) != 1 or matches[0][1] != product:
        return reply | {"blocked": True}
    row = connection.execute(
        "SELECT " + metadata.COLUMNS + " FROM rotations r WHERE id=?", (matches[0][0],)
    ).fetchone()
    try:
        entry = metadata.project(access, row)
    except LibraryError as error:
        if error.code != "connected_unauthorized":
            raise
        return reply | {"blocked": True}
    return reply | {"entry": entry} if entry["can_edit"] else reply | {"blocked": True}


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


def _visible_scope(access, request):
    groups = access.owners(access.principal.group) if access.principal.group else ()
    clause = ("1" if access.principal.controller else "r.private=0") + (
        " OR r.owner_group IN (" + ",".join("?" for _ in groups) + ")" if groups else ""
    )
    clause, parameters = "(" + clause + ")", list(groups)
    clause += " AND r.deleted=? AND r.product=?"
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
    return clause, parameters


def _review_category(catalog, access, request, product):
    if request["policy_revision"] != access.revision:
        raise LibraryError("connected_unauthorized")
    if request["generation"] != catalog.records.generation:
        raise LibraryError("stale_generation")
    identity = request["category_id"]
    row = catalog.connection.execute(
        "SELECT name,parent_id,revision FROM rotation_categories WHERE id=?", (identity,)
    ).fetchone()
    if row is None:
        raise LibraryError("category_missing")
    response = dict(
        collection=request["collection"],
        generation=str(request["generation"]),
        policy_revision=str(access.revision),
        category=dict(id=identity, name=row[0], parent=row[1], revision=str(row[2])),
    )
    if (source := request.get("source")) is not None:
        response["source"] = metadata.move_checks(catalog, access, (source,), product=product)[0]
    else:
        clause, parameters = _visible_scope(
            access, dict(trashed=False, product=product, category_id=identity)
        )
        response["rotations"] = catalog.connection.execute(
            "SELECT COUNT(*) FROM rotations r WHERE " + clause, parameters
        ).fetchone()[0]
    return response


def _page(catalog, access, request, last, page_bytes):
    clause, parameters = _visible_scope(access, request)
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
    if request.get("sort") == "recent":
        return _recent_page(catalog, access, request, last, page_bytes, clause, parameters)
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


def _recent_boundary(entry, trashed):
    stamp = entry["deleted_utc" if trashed else "created_utc"]
    instant, remainder = _timestamp_key(stamp)

    delta = instant.astimezone(UTC) - datetime(1970, 1, 1, tzinfo=UTC)
    ticks = (delta.days * 86400 + delta.seconds) * 10_000_000 + delta.microseconds * 10 + remainder
    return f"{ticks}:{entry['id']}"


def _recent_page(catalog, access, request, last, page_bytes, clause, parameters):
    if last:
        try:
            timestamp, identity = last.split(":", 1)
            ticks = int(timestamp)
            if str(ticks) != timestamp or not -(2**63) <= ticks < 2**63:
                raise ValueError()
            identity = _identity(identity)
        except ValueError, LibraryError:
            raise LibraryError("stale_rotation_cursor") from None
        # Give the planner an explicit lower start position for the descending
        # index scan, then enforce the identity tie-break within that timestamp.
        clause += " AND r.recent_ticks<=? AND (r.recent_ticks<? OR r.id>?)"
        parameters.extend((ticks, ticks, identity))
    rows = catalog.connection.execute(
        f"SELECT {metadata.COLUMNS} FROM rotations r WHERE {clause} ORDER BY r.recent_ticks DESC,r.id LIMIT ?",
        (*parameters, request["limit"] + 1),
    ).fetchall()
    return bounded_page(
        rows, lambda row: metadata.project(access, row), request["limit"], page_bytes=page_bytes
    )
