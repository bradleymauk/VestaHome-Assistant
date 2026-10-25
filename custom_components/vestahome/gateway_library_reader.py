"""Host-only transactional snapshot reads; no endpoint, authority or cache owner.

Reuse the Library's validated logical serializers inside ONE read transaction.
The bytes are an internal Python handoff, not a frozen cross-platform page API.
"""

import json
from dataclasses import dataclass

from . import library_catalog_pages, library_catalog_wire, library_wire
from .domain.library import LibraryError, _identity
from .gateway_identity import CoordinatorIdentity
from .gateway_library_read import SnapshotReadPage
from .gateway_snapshot_stamp import SnapshotStamp
from .library_catalog_repository import CatalogRepository
from .library_database import _off_loop
from .library_installation import InstallationRepository
from .library_pages import PageCursor


@dataclass(frozen=True, slots=True, repr=False)
class LibraryReadRequest:
    """Bounded immutable host request; deliberately excludes all write commands."""

    kind: str
    identity: str | None = None
    category_id: str | None = None
    trashed: bool = False
    limit: int = 32
    cursor: PageCursor | None = None

    def __post_init__(self):
        if (
            self.kind not in ("categories", "boards", "board", "original")
            or type(self.kind) is not str
            or type(self.trashed) is not bool
            or type(self.limit) is not int
            or not 1 <= self.limit <= 64
        ):
            raise LibraryError("invalid_library_read")
        for identity in (self.identity, self.category_id):
            if identity is not None:
                _identity(identity)
        if self.kind in ("board", "original"):
            if (
                self.identity is None
                or self.category_id is not None
                or self.trashed
                or self.cursor is not None
                or self.limit != 32
            ):
                raise LibraryError("invalid_library_read")
        elif self.identity is not None or (
            self.kind == "categories" and (self.category_id is not None or self.trashed)
        ):
            raise LibraryError("invalid_library_read")
        if self.cursor is not None:
            value = self.cursor
            if (
                type(value) is not PageCursor
                or type(value.scope) is not tuple
                or len(value.scope) != 3
                or type(value.scope[0]) is not str
                or type(value.scope[2]) is not bool
                or value.scope
                != (
                    "catalog-categories" if self.kind == "categories" else "catalog-items",
                    self.category_id,
                    self.trashed,
                )
                or type(value.generation) is not int
                or not 0 <= value.generation <= 2**63 - 1
                or type(value.position) is not int
                or not 0 <= value.position <= 2**63 - 1
            ):
                raise LibraryError("invalid_library_read")
            _identity(value.collection_id)
            _identity(value.identity)


def validate_inputs(identity, request, expected):
    """Reject mutable/untyped host inputs before retaining a worker call."""
    if (
        type(identity) is not CoordinatorIdentity
        or type(request) is not LibraryReadRequest
        or (expected is not None and type(expected) is not SnapshotStamp)
        or (request.cursor is not None and expected is None)
        or (
            expected is not None
            and (expected.coordinator, expected.history) != (identity.coordinator, identity.history)
        )
    ):
        raise LibraryError("invalid_library_read")


def read_snapshot(repository, identity, request, expected):
    """Read-only worker adapter. Caller must hold live principal/identity leases."""
    _off_loop()
    validate_inputs(identity, request, expected)
    if type(repository) is InstallationRepository:
        repository = repository.repository
    if type(repository) is not CatalogRepository:
        # Do not migrate a legacy store, create missing content or invent a catalog.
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
        data = library_wire.page(
            library_catalog_pages.categories(
                catalog, limit=request.limit, cursor=request.cursor, include_counts=True
            )
        )
    elif request.kind == "boards":
        data = library_catalog_wire.page(
            library_catalog_pages.items(
                catalog,
                limit=request.limit,
                cursor=request.cursor,
                category_id=request.category_id,
                trashed=request.trashed,
                include_details=request.trashed,
            )
        )
    elif request.kind == "board":
        data = library_wire.item(catalog.records.item(request.identity)) | {"is_original": False}
    else:
        data = library_catalog_wire.original(
            (catalog.catalog.asset(request.identity), catalog.get(request.identity))
        )
    # Catalog binding and logical content are read under this same SQL snapshot.
    binding = catalog.connection.execute(
        "SELECT catalog_id,revision,manifest_sha256 FROM catalog_state"
    ).fetchone()
    payload = json.dumps(
        {
            "kind": request.kind,
            "catalog": {"id": binding[0], "revision": str(binding[1]), "sha256": binding[2].hex()},
            "data": data,
        },
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return SnapshotReadPage(stamp, payload)
