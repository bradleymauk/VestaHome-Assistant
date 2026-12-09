"""Saved-rotation summary projection without constructing playback messages."""

from .domain.connected_access import COLOR_FIELD, Resource, evaluate
from .domain.connected_ownership import Ownership
from .domain.hashtags import HashtagSet, can_edit, can_view
from .domain.library import LibraryError, _identity
from .domain.library_names import comparison_key, normalize_name
from .domain.rotations import MINIMUM_OCCURRENCES
from .domain.saved_rotation import _timestamp, _timestamp_key
from .library_database import LibraryStorageError

COLUMNS = (
    "r.id,r.category_id,r.revision,r.owner_group,r.private,r.created_utc,r.deleted,"
    "r.creator,r.lineage,r.name_key,json_extract(r.payload,'$.name'),"
    "json_extract(r.payload,'$.tags'),json_array_length(r.payload,'$.definition.entries'),"
    "json_extract(r.payload,'$.deletedUtc'),"
    "json_extract(r.payload,'$.id'),json_extract(r.payload,'$.categoryId'),"
    "json_extract(r.payload,'$.revision'),json_extract(r.payload,'$.ownerGroupId'),"
    "json_extract(r.payload,'$.isPrivate'),json_extract(r.payload,'$.createdUtc'),"
    "json_extract(r.payload,'$.isDeleted'),json_type(r.payload,'$.tags'),"
    "json_type(r.payload,'$.definition.entries'),json_type(r.payload,'$.isPrivate'),"
    "json_type(r.payload,'$.isDeleted'),json_type(r.payload,'$.revision'),"
    "json_extract(r.payload,'$.version'),json_type(r.payload,'$.version'),"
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
        identity, category = _identity(row[0]), _identity(row[1])
        if (
            row[2] < 1
            or row[4] not in (0, 1)
            or row[6] not in (0, 1)
            or normalize_name(row[10]) != row[10]
            or comparison_key(row[10]).encode("utf-8") != row[9]
            or row[14:21] != (identity, category, row[2], row[3], row[4], row[5], row[6])
            or row[21:23] != ("array", "array")
            or row[23] not in ("true", "false")
            or row[24] not in ("true", "false")
            or row[25] != "integer"
            or row[26] != 1
            or row[27] != "integer"
        ):
            raise ValueError()
        _timestamp(row[5])
        if bool(row[6]) != (row[13] is not None):
            raise ValueError()
        if row[13] is not None and _timestamp_key(row[13]) < _timestamp_key(row[5]):
            raise ValueError()
        original = Ownership(row[3], row[7], bool(row[4]), row[8])
        ownership = Ownership(
            access.owner(original.owner_group),
            original.creator_computer,
            original.private,
            original.lineage,
        )
        tags = HashtagSet.from_json(row[11])
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None
    deleted = bool(row[6])
    if not can_view(access.principal, ownership, deleted=deleted):
        raise LibraryError("connected_unauthorized")
    return dict(
        id=identity,
        name=row[10],
        category_id=category,
        revision=str(row[2]),
        tags=list(tags.display),
        private=bool(row[4]),
        ownership=ownership.as_data(),
        created_utc=row[5],
        available=not deleted
        and row[12] >= MINIMUM_OCCURRENCES
        and bool(row[28])
        and not (access.principal.controller and ownership.private),
        can_edit=can_edit(access.principal, ownership, deleted=deleted),
        trashed=deleted,
        deleted_utc=row[13],
        kind="rotation",
        **native_recovery(access, ownership, deleted),
    )


def read(catalog, access, identity, *, product="Flagship"):
    from .rotation_records import PRODUCT_SQL

    row = catalog.connection.execute(
        "SELECT " + COLUMNS + " FROM rotations r WHERE r.id=? AND " + PRODUCT_SQL + "=?",
        (identity, product),
    ).fetchone()
    if row is None:
        raise LibraryError("unknown_rotation")
    return project(access, row)


def move_checks(catalog, access, identities, *, product="Flagship"):
    """Read only the fields needed to compare captured targets before a write."""
    from .rotation_records import PRODUCT_SQL

    placeholders = ",".join("?" for _ in identities)
    rows = catalog.connection.execute(
        "SELECT "
        + COLUMNS
        + f" FROM rotations r WHERE r.id IN ({placeholders}) AND "
        + PRODUCT_SQL
        + "=?",
        (*identities, product),
    )
    by_id = {row[0]: row for row in rows}
    if len(by_id) != len(identities):
        raise LibraryError("unknown_rotation")
    fields = ("id", "category_id", "revision", "trashed", "can_edit")
    return [
        {field: summary[field] for field in fields}
        for summary in (project(access, by_id[identity]) for identity in identities)
    ]
