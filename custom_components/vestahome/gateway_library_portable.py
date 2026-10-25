"""Portable Library response v1 over the existing authorized retained SQL worker."""

import json
from dataclasses import asdict, dataclass

from .domain.library import LibraryError, _identity
from .gateway_library_read import SnapshotReadPage
from .gateway_snapshot_stamp import SnapshotStamp
from .library_catalog_repository import CatalogRepository
from .library_database import _off_loop
from .library_installation import InstallationRepository


def validate_response(data, request, kind, catalog, expected=None, after=None):
    """Independent strict portable response admission; false never means empty."""
    from .gateway_library_response import validate_response as validate

    return validate(data, request, kind, catalog, expected, after)


@dataclass(frozen=True, slots=True, repr=False)
class PortableReadRequest:
    """Host-owned request correlation and keyset position, never permission."""

    request: str
    kind: str
    after: str | None = None
    limit: int = 32

    def __post_init__(self):
        _identity(self.request)
        if self.after is not None:
            _identity(self.after)
        if (
            self.kind not in ("categories", "boards")
            or type(self.kind) is not str
            or type(self.limit) is not int
            or not 1 <= self.limit <= 32
        ):
            raise LibraryError("invalid_library_read")


def validate_portable_inputs(identity, request, expected):
    from .gateway_identity import CoordinatorIdentity

    if (
        type(identity) is not CoordinatorIdentity
        or type(request) is not PortableReadRequest
        or (expected is not None and type(expected) is not SnapshotStamp)
        or (request.after is not None and expected is None)
    ):
        raise LibraryError("invalid_library_read")
    if expected is not None and (expected.coordinator, expected.history) != (
        identity.coordinator,
        identity.history,
    ):
        raise LibraryError("invalid_library_read")


def read_portable(repository, identity, request, expected):
    """No startup/migration or new authority: one read-only catalog transaction."""
    _off_loop()
    validate_portable_inputs(identity, request, expected)
    if type(repository) is InstallationRepository:
        repository = repository.repository
    if type(repository) is not CatalogRepository:
        raise LibraryError("unsupported_library_read")
    return repository._transaction(lambda catalog: _read(catalog, identity, request, expected))


def _read(catalog, identity, request, expected):
    catalog.guard()
    collection = catalog.connection.execute(
        "SELECT collection_id FROM collection WHERE singleton=1"
    ).fetchone()[0]
    stamp = SnapshotStamp(
        identity.coordinator, identity.history, collection, catalog.records.generation
    )
    if expected is not None and stamp != expected:
        raise LibraryError("stale_library_snapshot")
    if request.kind == "categories":
        query = "SELECT id,0 FROM categories WHERE id>? ORDER BY id LIMIT ?"
    else:
        query = "SELECT id,original FROM (SELECT id,0 AS original FROM items UNION ALL SELECT id,1 FROM catalog_overlays) WHERE id>? ORDER BY id LIMIT ?"
    rows = catalog.connection.execute(query, (request.after or "", request.limit + 1)).fetchall()
    selected = rows[: request.limit]
    entries = [
        _category(catalog, row[0])
        if request.kind == "categories"
        else _board(catalog, row[0], row[1])
        for row in selected
    ]
    binding = catalog.connection.execute(
        "SELECT catalog_id,revision,manifest_sha256 FROM catalog_state"
    ).fetchone()
    payload = {
        "version": 1,
        "request": request.request,
        "kind": request.kind,
        "stamp": {"version": 1, **asdict(stamp)},
        "catalog": {"id": binding[0], "revision": str(binding[1]), "sha256": binding[2].hex()},
        "entries": entries,
        "next": selected[-1][0] if len(rows) > request.limit else None,
    }
    payload["stamp"]["generation"] = str(stamp.generation)
    return SnapshotReadPage(
        stamp, json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode()
    )


def _category(catalog, identity):
    value, position, active = catalog.records.category_state(identity)
    return {
        "id": value.id,
        "name": value.name,
        "revision": str(value.revision),
        "position": str(position),
        "active": active,
    }


def _board(catalog, identity, original):
    if original:
        asset, state = catalog.catalog.asset(identity), catalog.get(identity)
        return {
            "id": identity,
            "name": asset.name,
            "category": state.category_id,
            "revision": str(state.revision),
            "position": str(state.order),
            "state": "original-purged"
            if state.purged
            else "original-deleted"
            if state.hidden
            else "original",
            "message": json.loads(asset.message.to_json()),
            "captured": None,
            "deleted": None,
            "deleted_category": None,
            "replacement": state.replacement_id,
        }
    value = catalog.records.item(identity)
    return {
        "id": identity,
        "name": value.name,
        "category": value.category_id,
        "revision": str(value.revision),
        "position": str(value.order),
        "state": "deleted" if value.trashed else "active",
        "message": json.loads(value.message.to_json()),
        "captured": value.captured_utc,
        "deleted": value.deleted_utc,
        "deleted_category": value.deleted_category_name,
        "replacement": None,
    }
