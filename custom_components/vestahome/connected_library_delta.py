"""Verified post-commit projections for bounded owned Library changes."""

import logging

from . import library_receipts
from .connected_library_projection import (
    active_board_category_counts,
    deleted_originals_visible,
    item_visibility,
    joined_item_visibility,
)
from .domain.library import LibraryError
from .library_database import LibraryStorageError
from .library_pages import originals_visible
from .library_records import category_metadata_fields, item_metadata_fields

COMMANDS = frozenset({"create", "copy", "overwrite", "move", "move_original", "reorder_categories"})
ROTATION_ROW_CHANGES = frozenset(
    {
        "rotation_save",
        "rotation_move",
        "rotation_rename",
        "rotation_set_tags",
        "rotation_delete",
        "rotation_restore",
    }
)
ROTATION_BATCH_CHANGES = frozenset({"rotation_delete_selected", "rotation_restore_selected"})
ROTATION_CATEGORY_CHANGES = frozenset({"rotation_add_category", "rotation_update_category"})
ROTATION_CHANGES = ROTATION_ROW_CHANGES | ROTATION_BATCH_CHANGES | ROTATION_CATEGORY_CHANGES
_LOGGER = logging.getLogger(__name__)


def _decline_peer(reason):
    # Fixed labels only: never record identities, receipt contents or private data.
    _LOGGER.debug("Library peer delta unavailable: reason=%s", reason)
    return None


def privacy_changes_only_target(catalog, arguments):
    if not arguments["private"]:
        return True
    identity = arguments["identity"]
    connection = catalog.connection
    return (
        connection.execute(
            "SELECT 1 FROM rotation_sources WHERE source_id=? UNION ALL "
            "SELECT 1 FROM items i JOIN item_ownership o ON o.id=i.id "
            "WHERE i.id!=? AND i.trashed=1 AND o.private=0 AND o.lineage="
            "(SELECT lineage FROM item_ownership WHERE id=?) LIMIT 1",
            (identity, identity, identity),
        ).fetchone()
        is None
    )


def project_privacy(access, collection, generation, receipt, arguments):
    if len(receipt.references) != 1:
        return None
    identity, revision = receipt.references[0]
    return dict(
        format=1,
        collection=collection,
        base_generation=str(generation),
        generation=str(receipt.generation),
        policy_revision=str(access.revision),
        entries=[dict(id=identity, revision=str(revision), private=arguments["private"])],
        category_order=None,
    )


def delete_changes_only_target(catalog, identity):
    return catalog.linked(identity) is None and not _has_rotation_sources(catalog, (identity,))


def _has_rotation_sources(catalog, identities):
    placeholders = ",".join("?" for _ in identities)
    return (
        catalog.connection.execute(
            f"SELECT 1 FROM rotation_sources WHERE source_id IN ({placeholders}) LIMIT 1",
            tuple(identities),
        ).fetchone()
        is not None
    )


def capture_saved_board_deletes(catalog, identities):
    """Capture revisions for selected boards and rotations pruned by the delete."""
    if any(identity in catalog._ranks for identity in identities):
        return None, (), "catalog_original"
    metadata = _capture_board_metadata(catalog, identities)
    if metadata is None:
        return None, (), "linked_overlay"
    # Each distinct source advances a rotation once, even when it occurs repeatedly.
    placeholders = ",".join("?" for _ in identities)
    rotations = catalog.connection.execute(
        "SELECT r.id, r.revision + count(DISTINCT s.source_id) "
        "FROM rotation_sources s JOIN rotations r ON r.id=s.rotation_id "
        f"WHERE s.source_id IN ({placeholders}) GROUP BY r.id ORDER BY r.id LIMIT 33",
        tuple(identities),
    ).fetchall()
    if len(rotations) > 32:
        return None, (), "rotation_limit"
    boards = tuple((identity, metadata[identity][0]["revision"] + 1) for identity in identities)
    return boards, rotations, None


def log_saved_delete_delta_omission(reason):
    _LOGGER.debug("Library Saved board batch delete delta unavailable: reason=%s", reason)


def capture_board_delete_rotations(catalog, identity):
    if catalog.linked(identity) is not None:
        _LOGGER.debug("Library board delete delta unavailable: linked_overlay")
        return None
    rows = catalog.connection.execute(
        "SELECT r.id,r.revision FROM rotations r WHERE EXISTS "
        "(SELECT 1 FROM rotation_sources s WHERE s.source_id=? AND s.rotation_id=r.id) "
        "ORDER BY r.id LIMIT 33",
        (identity,),
    ).fetchall()
    if len(rows) > 32:
        _LOGGER.debug("Library board delete delta unavailable: rotation_limit")
        return None
    return tuple((identity, revision + 1) for identity, revision in rows)


def project_board_row(
    repository, catalog, access, collection, generation, receipt, command, *, rotations=()
):
    if len(receipt.references) != 1:
        return None
    try:
        if command in {"rename", "move", "edit", "set_tags"}:
            entry = _edited_board(catalog, access, *receipt.references[0])
        else:
            entry = _entry(repository, catalog, access, command, *receipt.references[0])
        rotation_rows = _rotation_rows(catalog, access, rotations)
    except LibraryError, LibraryStorageError:
        if command == "delete":
            _LOGGER.debug("Library board delete delta unavailable: projection_unverified")
        return None
    delta = dict(
        format=1,
        collection=collection,
        base_generation=str(generation),
        generation=str(receipt.generation),
        policy_revision=str(access.revision),
        entries=[entry],
        category_order=None,
    )
    if rotation_rows:
        delta["rotations"] = rotation_rows
    return delta


def project_removals(access, collection, generation, receipt, removals):
    if receipt.references or receipt.affected != len(removals):
        return None
    return dict(
        format=1,
        collection=collection,
        base_generation=str(generation),
        generation=str(receipt.generation),
        policy_revision=str(access.revision),
        entries=[],
        category_order=None,
        removed=[[row["identity"], str(row["revision"])] for row in removals],
    )


def capture_board_purges(catalog, identities):
    """Read exact pre-removal metadata for ordinary, uncoupled Deleted Boards."""
    if any(identity in catalog._ranks for identity in identities):
        return None
    metadata = _capture_board_metadata(catalog, identities)
    if (
        metadata is None
        or any(not item["trashed"] for item, _ in metadata.values())
        or _has_rotation_sources(catalog, identities)
    ):
        return None
    return tuple(
        {"identity": identity, "revision": metadata[identity][0]["revision"]}
        for identity in identities
    )


def capture_board_restores(catalog, identities):
    if any(identity in catalog._ranks for identity in identities):
        return None
    metadata = _capture_board_metadata(catalog, identities)
    if metadata is None or any(not active for _item, active in metadata.values()):
        return None
    return tuple((identity, metadata[identity][0]["revision"] + 1) for identity in identities)


def _capture_board_metadata(catalog, identities):
    """Capture bounded metadata between full admission and fresh mutation checks."""
    from .domain.library import _identity

    if not 1 <= len(identities) <= 64 or len(set(identities)) != len(identities):
        raise LibraryError("invalid_recovery_selection")
    for identity in identities:
        _identity(identity)
    catalog.guard()
    rows = catalog.connection.execute(
        "SELECT i.id,i.name,i.category_id,i.captured_utc,i.rank,i.revision,i.trashed,"
        "i.deleted_utc,i.device_type,i.deleted_category_name,i.name_key,"
        "c.id,c.name,c.revision,c.position,c.active,c.name_key,o.id "
        "FROM items i LEFT JOIN categories c ON c.id=i.category_id "
        "LEFT JOIN catalog_overlays o ON o.replacement_id=i.id WHERE i.id IN ("
        + ",".join("?" for _ in identities)
        + ")",
        tuple(identities),
    ).fetchall()
    found = {row[0]: row for row in rows}
    result = {}
    for identity in identities:
        if identity not in found:
            # Preserve missing versus permanently removed failures at their owner.
            catalog.records.item(identity)
            raise LibraryStorageError("invalid_library_store")
        row = found[identity]
        if row[17] is not None:
            catalog.linked(identity)  # Retain complete overlay validation before fallback.
            return None
        if row[11] is None:
            raise LibraryError("category_missing")
        item = item_metadata_fields(row[:11], products=catalog.records.products)
        category, _position, active = category_metadata_fields(row[11:17])
        if category.id != item["category_id"]:
            raise LibraryStorageError("invalid_library_store")
        result[identity] = item, active
    return result


def project_restores(
    repository, catalog, access, collection, generation, receipt, command, rows, *, rotations=()
):
    if receipt.references or receipt.affected != len(rows):
        return None
    delta = dict(
        format=1,
        collection=collection,
        base_generation=str(generation),
        generation=str(receipt.generation),
        policy_revision=str(access.revision),
        entries=[],
        category_order=None,
    )
    try:
        if command in {"rotation_restore_selected", "rotation_delete_selected"}:
            delta["rotations"] = _rotation_rows(catalog, access, rows)
        elif command == "delete_selected":
            positions = (
                _board_positions(
                    catalog, access, [identity for identity, _revision in rows], deleted=True
                )
                if len(rows) > 1
                else None
            )
            delta["entries"] = [
                _deleted_board(
                    catalog,
                    access,
                    identity,
                    revision,
                    position=positions[identity] if positions is not None else None,
                )
                for identity, revision in rows
            ]
            if rotations:
                delta["rotations"] = _rotation_rows(catalog, access, rotations)
        elif command == "restore_selected":
            positions = (
                _board_positions(catalog, access, [identity for identity, _revision in rows])
                if len(rows) > 1
                else None
            )
            delta["entries"] = [
                _restored_board(
                    catalog,
                    access,
                    identity,
                    revision,
                    position=positions[identity] if positions is not None else None,
                )
                for identity, revision in rows
            ]
        else:
            delta["entries"] = [
                _entry(repository, catalog, access, command, identity, revision)
                for identity, revision in rows
            ]
    except LibraryError, LibraryStorageError:
        return None
    return delta


def _deleted_board(catalog, access, identity, revision, *, position=None):
    item = _lifecycle_board(catalog, access, identity, revision, deleted=True)
    return dict(
        id=identity,
        revision=str(revision),
        deleted_utc=item["deleted_utc"],
        position=_position(catalog, access, identity, False, True)
        if position is None
        else position,
    )


def _restored_board(catalog, access, identity, revision, *, position=None):
    item = _lifecycle_board(catalog, access, identity, revision, deleted=False)
    return dict(
        id=identity,
        revision=str(revision),
        category_id=item["category_id"],
        name=item["name"],
        device_type=item["device_type"],
        is_original=False,
        trashed=False,
        position=_position(catalog, access, identity, False, False)
        if position is None
        else position,
    )


def _lifecycle_board(catalog, access, identity, revision, *, deleted):
    resource, item = catalog.records.board_metadata(catalog, identity)
    if item["is_original"] or item["trashed"] != deleted or item["revision"] != revision:
        raise LibraryError("stale_revision")
    if access.decision("View", resource) != "Allowed":
        raise LibraryError("connected_unauthorized")
    return item


def project_category_edit(
    catalog,
    access,
    collection,
    generation,
    receipt,
    command,
    arguments,
    members,
    rotation_counts=None,
):
    if command == "rename_category":
        return project_category(catalog, access, collection, generation, receipt, creation=False)
    if command == "delete_category":
        # A product page cannot reconstruct other products' moves or overlay changes.
        if (
            arguments.get("disposition") != "keep"
            or receipt.affected != len(members.saved)
            or receipt.affected > 32
            or members.assigned
            or members.linked
            or any(product != catalog.records.product_scope for product in members.saved.values())
        ):
            return None
    if command == "rotation_delete_category" and (
        rotation_counts is None or sum(rotation_counts) > 32
    ):
        return None
    delta = dict(
        format=1,
        collection=collection,
        base_generation=str(generation),
        generation=str(receipt.generation),
        policy_revision=str(access.revision),
        entries=[],
        category_order=None,
    )
    if command == "rotation_update_category":
        identity = arguments["identity"]
        row = catalog.connection.execute(
            "SELECT name,parent_id,revision FROM rotation_categories WHERE id=?", (identity,)
        ).fetchone()
        if row is None:
            return None
        delta["rotation_category"] = dict(
            id=identity, name=row[0], parent=row[1], revision=str(row[2])
        )
    elif command == "rotation_delete_category":
        folders, rotations = rotation_counts
        delta["rotation_category_counts"] = dict(folders=folders, rotations=rotations)
    return delta


def retain_peer_change(catalog, token, command, arguments, receipt, *, isolated):
    product = catalog.records.product_scope
    if command not in COMMANDS | ROTATION_CHANGES | {
        "add_category",
        "rename",
        "edit",
        "set_tags",
    } or arguments.get("transfer_ownership"):
        return None
    if not isolated:
        return None
    order = tuple(arguments["identities"]) if command == "reorder_categories" else None
    if order is not None and len(order) > 512:
        return None
    references = tuple(receipt.references)
    projected = references
    if command in ROTATION_BATCH_CHANGES:
        if references or not 1 <= receipt.affected == len(arguments["targets"]) <= 32:
            return None
        projected = tuple((row["identity"], row["revision"] + 1) for row in arguments["targets"])
    elif command in ROTATION_CATEGORY_CHANGES:
        if references or receipt.affected != 1:
            return None
        projected = ((arguments["identity"], arguments.get("revision", 0) + 1),)
    return (
        receipt.generation,
        token,
        references,
        order,
        command,
        product,
        projected,
        receipt.affected,
    )


def move_floors(repository, generation):
    """Report contiguous, committed category-only moves. Gaps break continuity."""
    with repository.peer_changes_lock:
        commands = {row[0]: row[4:6] for row in repository.peer_changes}
    floors = {}
    for kind, command, product in (
        ("boards", "move", "Flagship"),
        ("rotations", "rotation_move", "Flagship"),
        ("notes", "move", "Note"),
        ("board_renames", "rename", "Flagship"),
        ("note_renames", "rename", "Note"),
        ("note_rotations", "rotation_move", "Note"),
    ):
        floor = generation
        while commands.get(floor) == (command, product):
            floor -= 1
        floors[kind] = str(floor)
    for product, kind in (("Flagship", "board_edits"), ("Note", "note_edits")):
        floor = generation
        while (
            (change := commands.get(floor)) is not None
            and change[1] == product
            and change[0] in {"edit", "rename", "set_tags"}
        ):
            floor -= 1
        floors[kind] = str(floor)
    for product, kind in (("Flagship", "rotation_changes"), ("Note", "note_rotation_changes")):
        floor = generation
        while (change := commands.get(floor)) is not None and _rotation_change_for(change, product):
            floor -= 1
        floors[kind] = str(floor)
    return floors


def _rotation_change_for(change, product):
    command, source_product = change
    # Category identity is shared by both products. Row metadata is always scoped.
    return command in ROTATION_CATEGORY_CHANGES or (
        source_product == product and command in ROTATION_ROW_CHANGES | ROTATION_BATCH_CHANGES
    )


def _verified_peer_change(catalog, stamp, retained):
    _, token, references, _, _, _, _, affected = retained
    _, payload = library_receipts.lookup(catalog.records, token)
    if payload is None:
        return False
    receipt = library_receipts.decode_result(payload)
    return (
        receipt.generation == stamp
        and tuple(receipt.references) == references
        and receipt.affected == affected
    )


def _rotation_peer_delta(catalog, access, request, retained, product):
    if any(not _rotation_change_for(row[4:6], product) for row in retained.values()):
        return _decline_peer("product_changed")
    generation, base = request["generation"], request["base_generation"]
    rotations, categories = {}, {}
    try:
        for stamp in range(base + 1, generation + 1):
            row = retained[stamp]
            if not _verified_peer_change(catalog, stamp, row):
                return _decline_peer("receipt_unavailable")
            target = categories if row[4] in ROTATION_CATEGORY_CHANGES else rotations
            target.update(row[6])
        if not 1 <= len(rotations) + len(categories) <= 32:
            return _decline_peer("projection_limit")
        rows = _rotation_rows(catalog, access, rotations.items())
        folders = []
        for identity, revision in categories.items():
            current = catalog.connection.execute(
                "SELECT name,parent_id,revision FROM rotation_categories WHERE id=?", (identity,)
            ).fetchone()
            if current is None or current[2] != revision:
                return _decline_peer("category_changed")
            folders.append(
                dict(id=identity, name=current[0], parent=current[1], revision=str(revision))
            )
    except LibraryError, LibraryStorageError:
        return _decline_peer("projection_unverified")
    result = dict(
        format=1,
        collection=request["collection"],
        base_generation=str(base),
        generation=str(generation),
        policy_revision=str(access.revision),
        entries=[],
        category_order=None,
        rotations=rows,
        rotation_categories=folders,
    )
    if product == "Note":
        result["product"] = product
    return result


def peer_delta(repository, catalog, access, request):
    repository._collection(catalog, request["collection"])
    generation, base = request["generation"], request["base_generation"]
    if not 1 <= generation - base <= repository.peer_delta_generation_window:
        return _decline_peer("generation_window")
    if catalog.records.generation != generation:
        return _decline_peer("generation_changed")
    if access.revision != request["policy_revision"]:
        return _decline_peer("policy_changed")
    with repository.peer_changes_lock:
        retained = {row[0]: row for row in repository.peer_changes if base < row[0] <= generation}
    if len(retained) != generation - base:
        return _decline_peer("untracked_generation")
    product = request.get("product", "Flagship")
    if request.get("rotation_metadata") and any(
        row[4:6] != ("rotation_move", product) for row in retained.values()
    ):
        return _rotation_peer_delta(catalog, access, request, retained, product)
    if any(row[5] != product for row in retained.values()):
        return _decline_peer("product_changed")
    identities, rotations, categories, category_order = {}, {}, {}, None
    commands = {entry[4] for entry in retained.values()}
    if commands & (ROTATION_CHANGES - {"rotation_save", "rotation_move"}):
        return _decline_peer("projection_unverified")
    compact_kind = (
        next(iter(commands))
        if request.get("compact_moves")
        and commands in ({"move"}, {"rotation_move"})
        and all(len(entry[2]) == 1 for entry in retained.values())
        else None
    )
    try:
        for stamp in range(base + 1, generation + 1):
            change = retained[stamp]
            _, _, references, order, command, _, _, _ = change
            if not _verified_peer_change(catalog, stamp, change):
                return _decline_peer("receipt_unavailable")
            target = (
                rotations
                if command in {"rotation_save", "rotation_move"}
                else categories
                if command == "add_category"
                else identities
            )
            target.update(references)
            if order is not None:
                category_order = order
        if compact_kind is not None:
            rows = (
                _visible_active_board_rows(catalog, access, identities)
                if compact_kind == "move"
                else _rotation_rows(catalog, access, rotations.items())
            )
            if any(row.get("is_original") or row["trashed"] for row in rows):
                return _decline_peer("projection_unverified")
            result = dict(
                format=1,
                collection=request["collection"],
                base_generation=str(base),
                generation=str(generation),
                policy_revision=str(access.revision),
                entries=[],
                category_order=None,
                moves=dict(
                    kind="boards" if compact_kind == "move" else "rotations",
                    rows=[
                        {key: row[key] for key in ("id", "revision", "category_id")} for row in rows
                    ],
                ),
            )
            if product == "Note":
                result["product"] = product
            if compact_kind == "move" and (product == "Note" or "users_only" in request):
                result["active_counts"] = _peer_board_counts(catalog, access, request)
            return result
        if len(identities) + len(rotations) + len(categories) > 32:
            return _decline_peer("projection_limit")
        renamed = None
        if commands == {"rename"} and request.get("compact_moves"):
            renamed = _visible_active_board_rows(catalog, access, identities)
        edits, edit_counts = None, None
        if (
            request.get("board_metadata")
            and commands <= {"edit", "rename", "set_tags"}
            and renamed is None
        ):
            edits = _peer_board_edits(catalog, access, identities)
            if "users_only" in request:
                edit_counts = _peer_board_counts(catalog, access, request)
        elif (
            request.get("compact_moves")
            and identities
            and renamed is None
            and not commands.intersection({"create", "copy", "overwrite"})
        ):
            # Never substitute full frames for an unprovable metadata-only interval.
            return _decline_peer("projection_unverified")
        entries = (
            []
            if renamed is not None or edits is not None
            else _visible_entries(repository, catalog, access, identities)
        )
        added = []
        for identity, revision in categories.items():
            row, position, active = catalog.records.category_state(identity)
            if not active or revision != 1 or row.revision != revision:
                return _decline_peer("category_changed")
            added.append(
                dict(id=identity, name=row.name, revision=str(revision), position=position)
            )
        if added:
            ordered = catalog.connection.execute(
                "SELECT id FROM categories WHERE active=1 ORDER BY position LIMIT 513"
            ).fetchall()
            if len(ordered) > 512:
                return _decline_peer("category_limit")
            category_order = [row[0] for row in ordered]
        rotation_rows = _rotation_rows(catalog, access, rotations.items())
    except LibraryError, LibraryStorageError:
        return _decline_peer("projection_unverified")
    result = dict(
        format=1,
        collection=request["collection"],
        base_generation=str(base),
        generation=str(generation),
        policy_revision=str(access.revision),
        entries=entries,
        category_order=category_order,
    )
    if added:
        result["categories"] = added
    if rotation_rows:
        result["rotations"] = rotation_rows
    if renamed is not None:
        result["board_renames"] = renamed
    if edits is not None:
        result["board_edits"] = edits
        if edit_counts is not None:
            result["active_counts"] = edit_counts
    if product == "Note":
        result["product"] = product
    return result


def _peer_board_counts(catalog, access, request):
    return active_board_category_counts(
        catalog, access, include_originals=request.get("users_only") is False
    )


def _peer_board_edits(catalog, access, identities):
    from .library_tag_records import read_board_tags

    rows = []
    for summary in _visible_active_board_rows(catalog, access, identities):
        identity = summary["id"]
        revision = identities[identity]
        item = _lifecycle_board(catalog, access, identity, revision, deleted=False)
        rows.append(
            summary
            | dict(
                captured_utc=item["captured_utc"],
                position=_position(catalog, access, identity, False, False),
                tags=list(read_board_tags(catalog.connection, identity).display),
            )
        )
    return rows


def _visible_active_board_rows(catalog, access, identities):
    condition, parameters = item_visibility(access)
    rows = []
    for identity, revision in identities.items():
        match = catalog.connection.execute(
            f"SELECT revision,category_id,trashed,({condition}),name FROM items WHERE id=?",
            (*parameters, identity),
        ).fetchone()
        if match is None or match[0] != revision or match[2]:
            raise LibraryError("stale_revision")
        if match[3]:
            rows.append(
                dict(
                    id=identity,
                    revision=str(revision),
                    category_id=match[1],
                    trashed=False,
                    name=match[4],
                )
            )
    return rows


def _visible_entries(repository, catalog, access, identities, *, command="peer"):
    condition, parameters = item_visibility(access)
    entries = []
    for identity, revision in identities.items():
        if identity not in catalog._ranks:
            visible = catalog.connection.execute(
                f"SELECT ({condition}) FROM items WHERE id=?", (*parameters, identity)
            ).fetchone()
            if visible is None:
                raise LibraryError("item_missing")
            if not visible[0]:
                continue
        entries.append(_entry(repository, catalog, access, command, identity, revision))
    return entries


def project_category(catalog, access, collection, generation, receipt, *, creation=True):
    """Capture the receipt's category from the authorized transaction."""
    if len(receipt.references) != 1:
        return None
    identity, revision = receipt.references[0]
    try:
        row, position, active = catalog.records.category_state(identity)
    except LibraryError, LibraryStorageError:
        return None
    if not active or (creation and revision != 1) or row.revision != revision:
        return None
    return {
        "format": 1,
        "collection": collection,
        "base_generation": str(generation),
        "generation": str(receipt.generation),
        "policy_revision": str(access.revision),
        "entries": [],
        "category_order": None,
        "category": dict(id=identity, name=row.name, revision=str(revision), position=position),
    }


def project(repository, authority, actor, request, receipt):
    """Read at the exact committed generation or decline the optional projection."""
    command, generation = request["command"], request["generation"]
    collection, arguments = request["collection"], request["arguments"]
    if (
        command not in COMMANDS and command != "add_category"
    ) or receipt.generation != generation + 1:
        return None

    def operation(catalog):
        repository._collection(catalog, collection)
        repository._generation(catalog, receipt.generation)
        _, payload, original = repository._original(catalog, access, request["token"])
        if payload is None or original[1:3] != (access.revision, generation):
            return None
        if command == "move" and catalog.linked(arguments["identity"]) is not None:
            # A linked move can also revise the bundled overlay.
            return None
        if command == "add_category":
            return project_category(catalog, access, collection, generation, receipt)
        return {
            "format": 1,
            "collection": collection,
            "base_generation": str(generation),
            "generation": str(receipt.generation),
            "policy_revision": str(access.revision),
            "entries": [
                _entry(repository, catalog, access, command, identity, revision)
                for identity, revision in receipt.references
            ],
            "category_order": arguments["identities"] if command == "reorder_categories" else None,
        }

    def decorate_reply(delta, roles):
        if delta is not None and command != "add_category":
            from .connected_customization import decorate

            decorate(delta, roles)

    try:
        # The optional read gets its own entry and reply checks. Verify the
        # original's policy revision above even if the same actor is still approved.
        access = authority.capture(actor)
        return repository._run_authorized_transaction(
            operation, access, write=False, before_commit=None, on_verified=decorate_reply
        )
    except LibraryError, LibraryStorageError:
        # The write is already committed. A missing or unauthorized projection
        # leaves its receipt intact and lets the client perform a verified read.
        return None


def project_rotation(catalog, access, collection, generation, receipt):
    try:
        rows = _rotation_rows(catalog, access, receipt.references)
    except LibraryError, LibraryStorageError:
        return None
    return dict(
        format=1,
        collection=collection,
        base_generation=str(generation),
        generation=str(receipt.generation),
        policy_revision=str(access.revision),
        entries=[],
        category_order=None,
        rotations=rows,
    )


def project_rotation_category(catalog, access, collection, generation, receipt, arguments):
    """Project only the new folder from the same transaction as its receipt."""
    if receipt.affected != 1 or receipt.references:
        return None
    identity = arguments["identity"]
    row = catalog.connection.execute(
        "SELECT name,parent_id,revision FROM rotation_categories WHERE id=?", (identity,)
    ).fetchone()
    if row is None or tuple(row) != (arguments["name"], arguments["parent"], 1):
        return None
    return dict(
        format=1,
        collection=collection,
        base_generation=str(generation),
        generation=str(receipt.generation),
        policy_revision=str(access.revision),
        entries=[],
        category_order=None,
        rotation_category=dict(id=identity, name=row[0], parent=row[1], revision="1"),
    )


def _rotation_rows(catalog, access, references):
    from . import rotation_metadata

    references = tuple(references)
    rows = rotation_metadata.read_many(
        catalog,
        access,
        [identity for identity, _ in references],
        product=catalog.records.product_scope,
    )
    for row, (_, revision) in zip(rows, references, strict=True):
        if row["revision"] != str(revision):
            raise LibraryError("stale_revision")
    return rows


def _entry(repository, catalog, access, command, identity, revision, *, position=None):
    entry = repository._query(catalog, access, dict(op="get", identity=identity, presentation=True))
    if entry["revision"] != str(revision):
        raise LibraryError("stale_revision")
    original = entry["is_original"]
    deleted = entry["hidden"] if original else entry["trashed"]
    entry["tags"] = [] if original else list(catalog.records.item(identity).tags.display)
    if command in {"move", "move_original"}:
        del entry["message"]
    entry["position"] = (
        _position(catalog, access, identity, original, deleted) if position is None else position
    )
    return entry


def _edited_board(catalog, access, identity, revision):
    from .library_tag_records import read_board_tags

    # Read back in the receipt transaction. Never project a pre-write owner, rank or link.
    row = catalog.records.read_board_edit(identity, presentation=True)
    entry = row.metadata
    if entry["revision"] != revision or entry["trashed"] or row.original_id is not None:
        raise LibraryError("stale_revision")
    resource = catalog.records.saved_resource(
        row.ownership.owner_group, row.ownership.private, False, None
    )
    if access.decision("View", resource) != "Allowed":
        raise LibraryError("connected_unauthorized")
    rank = entry.pop("order")
    tags = read_board_tags(catalog.connection, identity)
    return entry | dict(
        is_original=False,
        revision=str(revision),
        position=_position(catalog, access, identity, False, False, rank=rank),
        ownership=row.ownership.as_data(),
        tags=list(tags.display),
        _last_saver=row.saver,
        frame_unchanged=True,
    )


def _include_originals(catalog, access, deleted):
    return originals_visible(
        catalog, deleted=deleted, show_deleted_originals=deleted_originals_visible(access)
    )


def _board_positions(catalog, access, identities, *, deleted=False):
    """Rank one visible lifecycle collection, filtering targets after ranking."""
    if (
        type(deleted) is not bool
        or not 1 <= len(identities) <= 64
        or len(set(identities)) != len(identities)
    ):
        raise LibraryError("invalid_recovery_selection")
    condition, parameters = item_visibility(access)
    rows = catalog.connection.execute(
        "WITH visible AS (SELECT id,rank FROM items WHERE trashed=? AND ("
        + condition
        + ") UNION ALL SELECT id,rank FROM catalog_overlays WHERE hidden=? AND purged=0 AND ?),"
        " ranked AS (SELECT id,row_number() OVER (ORDER BY rank DESC,id)-1 AS position FROM visible)"
        " SELECT id,position FROM ranked WHERE id IN (" + ",".join("?" for _ in identities) + ")",
        (
            int(deleted),
            *parameters,
            int(deleted),
            int(_include_originals(catalog, access, deleted)),
            *identities,
        ),
    ).fetchall()
    positions = dict(rows)
    if set(positions) != set(identities):
        raise LibraryError("connected_unauthorized")
    return positions


def _position(catalog, access, identity, original, deleted, *, rank=None):
    """Count the authorized predecessors using the ordinary page ordering."""
    connection = catalog.connection
    if rank is None:
        table = "catalog_overlays" if original else "items"
        rank = connection.execute(f"SELECT rank FROM {table} WHERE id=?", (identity,)).fetchone()[0]
    product = catalog.records.product_scope
    condition, parameters = joined_item_visibility(access, items="i")
    sql = (
        "SELECT (SELECT count(*) FROM main.items i JOIN main.item_ownership o ON o.id=i.id "
        f"WHERE i.device_type=? AND i.trashed=? AND ({condition}) "
        "AND (i.rank>? OR (i.rank=? AND i.id<?)))"
    )
    args = (product, int(deleted), *parameters, rank, rank, identity)
    if _include_originals(catalog, access, deleted):
        sql += (
            " + (SELECT count(*) FROM catalog_overlays WHERE hidden=? AND purged=0 "
            "AND (rank>? OR (rank=? AND id<?)))"
        )
        args += (int(deleted), rank, rank, identity)
    return connection.execute(sql, args).fetchone()[0]
