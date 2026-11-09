"""Author-bound rotation/category import; no publication or replay of existing origins."""

import json
from dataclasses import replace
from uuid import UUID

from . import rotation_records
from .domain.library import LibraryError
from .domain.library_names import comparison_key
from .domain.owned_merge_names import allocate
from .domain.rotation_sources import is_blank_source
from .domain.saved_rotation import ROOT_ID, SavedRotation
from .publication_author import computer_actor, resolve


def association(catalog, request, kind, identity):
    return catalog.connection.execute(
        "SELECT canonical FROM owned_merge_origins WHERE source=? AND kind=? AND identity=?",
        (request["source"], kind, identity),
    ).fetchone()


def category_identity(catalog, request, identity):
    if identity == ROOT_ID:
        return ROOT_ID
    found = association(catalog, request, "rotation_category", identity)
    if (
        found is None
        or catalog.connection.execute(
            "SELECT 1 FROM rotation_categories WHERE id=?", (found[0],)
        ).fetchone()
        is None
    ):
        raise LibraryError("merge_category_unavailable")
    return found[0]


def remap(catalog, request, definition):
    from .domain.rotations import BoardRotation, is_eligible_source

    if not definition.sources_eligible:
        raise LibraryError("merge_rotation_source")
    entries = []
    for occurrence in definition.entries:
        source_id = str(occurrence.board_id)
        if not is_blank_source(source_id) and source_id not in catalog._ranks:
            canonical = association(catalog, request, "board", source_id)
            if canonical is None:
                raise LibraryError("merge_rotation_source")
            source_id = canonical[0]
            if is_blank_source(source_id):
                raise LibraryError("merge_rotation_source")
        if not is_eligible_source(UUID(source_id)):
            raise LibraryError("merge_rotation_source")
        entries.append(replace(occurrence, board_id=UUID(source_id)))

    return BoardRotation(tuple(entries), definition.timing)


def create(catalog, repository, access, request):
    kind, entry = request["kind"], request["entry"]
    if kind == "rotation_category":
        parent = category_identity(catalog, request, entry["parent"])
        existing = catalog.connection.execute(
            "SELECT id,name FROM rotation_categories WHERE parent_id=? AND name_key=?",
            (parent, comparison_key(entry["name"]).encode()),
        ).fetchone()
        if existing:
            return existing[0], existing[1], None
        if access.principal.role != "Admin":
            raise LibraryError("merge_category_unavailable")
        identity = str(repository.new_id())
        catalog.connection.execute(
            "INSERT INTO rotation_categories VALUES(?,?,?,?,1)",
            (identity, entry["name"], comparison_key(entry["name"]).encode(), parent),
        )
        catalog.records.changed = True
        return identity, entry["name"], None
    if kind == "rotation_retired":
        # A later local retirement never erases a newer canonical shared edit.
        previous = association(catalog, request, "rotation", request["identity"])
        identity = previous[0] if previous else str(repository.new_id())
        if previous is None:
            catalog.connection.execute("INSERT INTO markers VALUES(?,1)", (identity,))
            catalog.records.changed = True
        return identity, "rotation", None
    retired = association(catalog, request, "rotation_retired", request["identity"])
    if retired:
        return retired[0], "rotation", None
    value = SavedRotation.from_json(json.dumps(entry))
    parent = category_identity(catalog, request, value.category_id)
    groups = access.owners(access.principal.group)
    clause = "deleted=0 AND (" + " OR ".join("owner_group IS ?" for _ in groups) + ")"

    def occupied(key):
        return (
            catalog.connection.execute(
                "SELECT 1 FROM rotations WHERE " + clause + " AND name_key=? LIMIT 1",
                (*groups, key.encode()),
            ).fetchone()
            is not None
        )

    count = catalog.connection.execute(
        "SELECT COUNT(*) FROM rotations WHERE " + clause, groups
    ).fetchone()[0]
    profile = resolve(computer_actor(access.actor.client), access.authority.store.read())
    name = (
        value.name
        if value.deleted
        else allocate(value.name, None if profile is None else profile["name"], occupied, count)
    )
    definition = remap(catalog, request, value.definition)
    from .connected_library_commands import ConnectedCommands
    from .rotation_commands import RotationCommands

    commands = RotationCommands(
        ConnectedCommands(catalog, access, new_id=repository.new_id, now=repository.now)
    )
    try:
        private = commands.source_privacy(definition, access.principal.group) or value.private
    except LibraryError:
        raise LibraryError("merge_rotation_source") from None
    identity = str(repository.new_id())
    stored = replace(
        value,
        id=identity,
        name=name,
        category_id=parent,
        definition=definition,
        owner_group=access.principal.group,
        private=private,
        revision=1,
    )
    rotation_records.write(catalog.records, stored, creator=access.actor.client, lineage=identity)
    return identity, name, computer_actor(access.actor.client)
