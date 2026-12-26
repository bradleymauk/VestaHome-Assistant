"""Saved-rotation summary projection without constructing playback messages."""

from .domain.connected_access import COLOR_FIELD, Resource, evaluate
from .domain.connected_ownership import Ownership
from .domain.hashtags import HashtagSet, can_edit, can_view
from .domain.library import LibraryError
from .domain.rotations import MINIMUM_OCCURRENCES
from .library_database import LibraryStorageError
from .library_tag_records import ROTATION_TAG_PROJECTION
from .rotation_records import METADATA_COLUMNS, decode_metadata

COLUMNS = (
    f"{METADATA_COLUMNS},r.creator,r.lineage,{ROTATION_TAG_PROJECTION},"
    f"NOT EXISTS(SELECT 1 FROM rotation_sources s WHERE s.rotation_id=r.id AND s.source_id='{COLOR_FIELD}')"
)


def native_recovery(access, ownership, deleted):
    """Native HA lifecycle affordances; portable edit metadata keeps its meaning."""
    if not access.principal.controller:
        return {}
    resource = Resource("LibraryItem", ownership.owner_group, ownership.private, deleted)
    return dict(
        can_restore=evaluate(access.principal, "Restore", resource) == "Allowed",
        can_purge=evaluate(access.principal, "Purge", resource) == "Allowed",
    )


def project(access, row):
    try:
        value = decode_metadata(row, HashtagSet.from_json(row[15]))
        original = Ownership(value.owner_group, row[13], value.private, row[14])
        ownership = Ownership(
            access.owner(original.owner_group),
            original.creator_computer,
            original.private,
            original.lineage,
        )
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None
    if not can_view(access.principal, ownership, deleted=value.deleted):
        raise LibraryError("connected_unauthorized")
    return dict(
        id=value.id,
        name=value.name,
        category_id=value.category_id,
        revision=str(value.revision),
        tags=list(value.tags.display),
        private=value.private,
        ownership=ownership.as_data(),
        created_utc=value.created_utc,
        available=not value.deleted
        and value.entry_count >= MINIMUM_OCCURRENCES
        and bool(row[16])
        and not (access.principal.controller and ownership.private),
        can_edit=can_edit(access.principal, ownership, deleted=value.deleted),
        trashed=value.deleted,
        deleted_utc=value.deleted_utc,
        kind="rotation",
        **native_recovery(access, ownership, value.deleted),
    )


def read(catalog, access, identity, *, product="Flagship"):
    row = catalog.connection.execute(
        "SELECT " + COLUMNS + " FROM rotations r WHERE r.id=? AND r.product=?",
        (identity, product),
    ).fetchone()
    if row is None:
        raise LibraryError("unknown_rotation")
    return project(access, row)


def read_many(catalog, access, identities, *, product):
    """Project verified summaries in request order for review and committed deltas."""
    if not identities:
        return []
    placeholders = ",".join("?" for _ in identities)
    rows = catalog.connection.execute(
        "SELECT " + COLUMNS + f" FROM rotations r WHERE r.id IN ({placeholders}) AND r.product=?",
        (*identities, product),
    )
    by_id = {row[0]: row for row in rows}
    if len(by_id) != len(identities):
        raise LibraryError("unknown_rotation")
    return [project(access, by_id[identity]) for identity in identities]


def move_checks(catalog, access, identities, *, product="Flagship"):
    """Read only the fields needed to compare captured targets before a write."""
    fields = ("id", "category_id", "revision", "trashed", "can_edit", "can_restore", "can_purge")
    return [
        {field: summary[field] for field in fields if field in summary}
        for summary in read_many(catalog, access, identities, product=product)
    ]
