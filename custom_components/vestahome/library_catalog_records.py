"""Transaction-local catalog overlay reads and writes.

The owner must validate startup, serialize one same-thread transaction, roll back
on failure, advance generation once when changed and acknowledge only after COMMIT.
The connected Library owns command admission.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime

from .connected_library_schema import OPERATION_PRODUCT_VERSION
from .domain._library_names import SAVED_CATEGORY_ID
from .domain.catalog_library import CatalogOverlay
from .domain.library import LibraryError, _identity
from .domain.library_names import comparison_key, mutable_board_identity
from .library_catalog_schema import CATALOG_ID, asset_row, baseline
from .library_database import LibraryDatabase, LibraryMetadata, LibraryStorageError, _off_loop
from .library_read_timing import policy_stage


@dataclass(frozen=True, slots=True, repr=False)
class _CategoryMembers:
    """One transaction's saved products, assigned original visibility and replacement links."""

    category: str
    saved: dict[str, str]
    assigned: dict[str, bool]
    linked: set[str]


class CatalogRecords:
    """Point reads and metadata writes over the caller's owned transaction."""

    def __init__(self, connection, text, *, records_factory, now=lambda: datetime.now(UTC)):
        _off_loop()
        if not connection.in_transaction:
            raise LibraryStorageError("catalog_transaction_required")
        self.connection, self.now = connection, now
        with policy_stage("metadata"):
            self.metadata: LibraryMetadata = LibraryDatabase._metadata(
                connection, integrity=False, expected_version=OPERATION_PRODUCT_VERSION
            )
        self.records = records_factory(connection, self.metadata.generation)
        if self.records.connection is not connection or not connection.in_transaction:
            raise LibraryStorageError("catalog_transaction_required")
        if (
            type(self.records.generation) is not int
            or self.records.generation != self.metadata.generation
        ):
            raise LibraryError("stale_generation")
        with policy_stage("catalog_setup"):
            self._load_catalog(text)

    @classmethod
    def from_records(cls, records, text, *, now=lambda: datetime.now(UTC)):
        """Revalidate existing records after intervening work in their transaction."""
        return cls(records.connection, text, records_factory=lambda *_: records, now=now)

    def _load_catalog(self, text):
        self.catalog, digest = baseline(text)
        self.note_color_field = "Note" in self.catalog.products
        self.has_mutable_originals = any(
            asset.preset_key != "FullColorSolid" for asset in self.catalog.assets
        )
        expected = (1, CATALOG_ID, self.catalog.revision, digest)
        if self.connection.execute(
            "SELECT * FROM catalog_state WHERE length(catalog_id)<=80 AND length(manifest_sha256)=32 LIMIT 2"
        ).fetchall() != [expected]:
            raise LibraryStorageError("invalid_library_store")
        self._ranks = {
            asset.identity: len(self.catalog.assets) - index
            for index, asset in enumerate(self.catalog.assets)
        }

    def guard(self):
        """Reject escaped transaction objects before any further record access."""
        _off_loop()
        if not self.connection.in_transaction:
            raise LibraryStorageError("catalog_transaction_required")
        reviewed = self.records.reviewed_edit
        current = (
            reviewed.generation
            if reviewed is not None
            else self.connection.execute("SELECT generation FROM collection").fetchone()[0]
        )
        if type(self.records.generation) is not int or self.records.generation != current:
            raise LibraryError("stale_generation")

    def get(self, identity, *, metadata_only=False):
        """Decode one overlay while returning its original content only from package data."""
        self.guard()
        _identity(identity)
        if identity not in self._ranks:
            raise LibraryError("original_missing")
        try:
            asset = self.catalog.asset(identity)
            registry = self.connection.execute(
                "SELECT * FROM catalog_assets WHERE id=? AND length(preset_key)<=80 AND length(CAST(name AS BLOB))<=320 AND length(name_key)<=640 AND length(category_id)=36",
                (identity,),
            ).fetchone()
            row = self.connection.execute(
                "SELECT revision,category_id,rank,hidden,purged,replacement_id FROM catalog_overlays WHERE id=? AND length(category_id)=36 AND (replacement_id IS NULL OR length(replacement_id)=36)",
                (identity,),
            ).fetchone()
            if registry != asset_row(asset, self._ranks[identity]) or row is None:
                raise ValueError()
            revision, category, rank, hidden, purged, linked = row
            limit = self.connection.execute("SELECT next_order FROM collection").fetchone()[0]
            if (
                revision < 1
                or not 1 <= rank <= limit
                or hidden not in (0, 1)
                or purged not in (0, 1)
                or purged > hidden
            ):
                raise ValueError()
            _, _, active = self.records.category_state(_identity(category))
            if not hidden and not active:
                raise ValueError()
            if linked is not None:
                linked = _identity(linked)
                name = (
                    self.records.item_metadata(linked)["name"]
                    if metadata_only
                    else self.records.item(linked).name
                )
                if not hidden or comparison_key(name) != comparison_key(asset.name):
                    raise ValueError()
            return CatalogOverlay(
                identity, revision, bool(hidden), bool(purged), linked, category, rank
            )
        except ValueError, TypeError, KeyError:
            raise LibraryStorageError("invalid_library_store") from None

    def _expected(self, identity, revision, generation):
        _off_loop()
        if not self.connection.in_transaction:
            raise LibraryStorageError("catalog_transaction_required")
        current = self.connection.execute("SELECT generation FROM collection").fetchone()[0]
        if (
            type(generation) is not int
            or generation != self.records.generation
            or generation != current
        ):
            raise LibraryError("stale_generation")
        state = self.get(identity)
        if type(revision) is not int or revision != state.revision:
            raise LibraryError("stale_revision")
        return state

    def linked(self, identity, *, metadata_only=False):
        """Probe the unique replacement association without scanning user payloads."""
        self.guard()
        _identity(identity)
        reviewed = self.records.reviewed_edit
        if reviewed is not None and reviewed.metadata["id"] == identity:
            if reviewed.original_id is None:
                return None
            return self.get(reviewed.original_id, metadata_only=metadata_only)
        row = self.connection.execute(
            "SELECT CASE WHEN length(id)=36 THEN id END FROM catalog_overlays WHERE replacement_id=?",
            (identity,),
        ).fetchone()
        if row is not None and row[0] is None:
            raise LibraryStorageError("invalid_library_store")
        return self.get(row[0], metadata_only=metadata_only) if row is not None else None

    def page_links(self, identities):
        """Read replacement links for a bounded metadata page without opening frames."""
        self.guard()
        identities = tuple(identities)
        if not identities:
            return {}
        placeholders = ",".join("?" for _ in identities)
        rows = self.connection.execute(
            "SELECT replacement_id, CASE WHEN length(id)=36 THEN id END "
            f"FROM catalog_overlays WHERE replacement_id IN ({placeholders})",
            identities,
        )
        links = {}
        for replacement, original in rows:
            if original is None or replacement in links:
                raise LibraryStorageError("invalid_library_store")
            state = self.get(original, metadata_only=True)
            if state.replacement_id != replacement:
                raise LibraryStorageError("invalid_library_store")
            links[replacement] = state.original_id
        return links

    def update(self, state, **changes):
        """Write one fenced overlay; commit and generation belong to the caller."""
        current = self._expected(state.original_id, state.revision, self.records.generation)
        updated = replace(current, revision=current.revision + 1, **changes)
        if not current.hidden and updated.hidden:
            if self.catalog.asset(current.original_id).preset_key == "FullColorSolid":
                raise LibraryError("protected_name")
            instant = self.now()
            if not isinstance(instant, datetime) or instant.tzinfo is None:
                raise LibraryError("invalid_clock")
            self.connection.execute(
                "INSERT INTO catalog_deletions VALUES (?,?) ON CONFLICT(id) DO UPDATE SET deleted_utc=excluded.deleted_utc",
                (
                    current.original_id,
                    instant.astimezone(UTC).isoformat().replace("+00:00", "Z"),
                ),
            )
        elif current.hidden and not updated.hidden:
            self.connection.execute(
                "DELETE FROM catalog_deletions WHERE id=?", (current.original_id,)
            )
        result = self.connection.execute(
            "UPDATE catalog_overlays SET revision=?,category_id=?,rank=?,hidden=?,purged=?,replacement_id=? "
            "WHERE id=? AND revision=?",
            (
                updated.revision,
                updated.category_id,
                updated.order,
                int(updated.hidden),
                int(updated.purged),
                updated.replacement_id,
                current.original_id,
                current.revision,
            ),
        )
        if result.rowcount != 1:
            raise LibraryError("stale_revision")
        self.records.changed = True
        if (not current.hidden and updated.hidden and updated.replacement_id is None) or (
            not current.purged and updated.purged
        ):
            from .rotation_records import remove_source

            remove_source(self.records, current.original_id)
        return updated

    def hide_original(self, identity, revision, generation):
        """Change visibility only; repeated current hide is an exact no-op."""
        state = self._expected(identity, revision, generation)
        if self.catalog.asset(identity).preset_key == "FullColorSolid":
            raise LibraryError("protected_name")
        if state.hidden:
            return state
        result = self.update(state, hidden=True)
        from .rotation_records import remove_source

        remove_source(self.records, identity)
        return result

    def move_original(self, identity, revision, generation, category_id):
        """Move one visible original's category metadata, retaining its logical payload/rank."""
        state = self._expected(identity, revision, generation)
        category = self.records.category(_identity(category_id))
        if state.hidden:
            raise LibraryError("invalid_lifecycle")
        if state.category_id == category.id:
            return state
        changed = self.connection.execute(
            "UPDATE catalog_overlays SET category_id=?,revision=revision+1 WHERE id=? AND revision=?",
            (category.id, identity, revision),
        )
        if changed.rowcount != 1:
            raise LibraryError("stale_revision")
        self.records.changed = True
        return replace(state, category_id=category.id, revision=revision + 1)

    def visible_count(self, category_id):
        self.guard()
        return self.connection.execute(
            "SELECT count(*) FROM catalog_overlays WHERE category_id=? AND hidden=0",
            (category_id,),
        ).fetchone()[0]

    def member_key(self, category_id, identity):
        self.guard()
        if identity not in self._ranks:
            return self.records.member_key(category_id, identity)
        state = self.get(identity)
        if state.hidden or state.category_id != category_id:
            raise LibraryError("invalid_order")
        return -state.order, identity

    def reorder(self, order):
        """Update only metadata for the caller-validated combined permutation."""
        self.guard()
        for identity in order:
            mutable_board_identity(identity)
        highest = self.connection.execute(
            "UPDATE collection SET next_order=next_order+? WHERE singleton=1 RETURNING next_order",
            (len(order),),
        ).fetchone()[0]
        for index, identity in enumerate(order):
            rank = highest - index
            if identity in self._ranks:
                self.update(self.get(identity), order=rank)
            else:
                state = self.linked(identity)
                self.connection.execute(
                    "UPDATE main.items SET rank=?,revision=revision+1 WHERE id=?", (rank, identity)
                )
                if state is not None:
                    self.update(state)
        self.records.changed = True

    def category_members(self, category):
        """Capture active Boards across the shared category once per admission."""
        self.guard()
        saved, linked = {}, set()
        for identity, product, original in self.connection.execute(
            "SELECT i.id,i.device_type,o.id FROM items i LEFT JOIN catalog_overlays o "
            "ON o.replacement_id=i.id WHERE i.category_id=? AND i.trashed=0",
            (category,),
        ):
            saved[identity] = product
            if original:
                linked.add(original)
        assigned = {
            identity: not hidden
            for identity, hidden in self.connection.execute(
                "SELECT id,hidden FROM catalog_overlays WHERE category_id=?", (category,)
            )
        }
        return _CategoryMembers(category, saved, assigned, linked)

    def retire_category(self, category, disposition, timestamp, members):
        """Coordinate fixed-size overlays and indexed user updates in one transaction."""
        self.guard()
        affected = members.assigned.keys() | members.linked
        for identity in sorted(affected, key=lambda key: self._ranks.get(key, 0), reverse=True):
            state = self.get(identity)
            assigned = identity in members.assigned
            changes = {}
            if assigned and (
                disposition != "delete"
                or self.catalog.asset(identity).preset_key == "FullColorSolid"
            ):
                changes["category_id"] = SAVED_CATEGORY_ID
            elif assigned and not state.hidden:
                changes["hidden"] = True
            if changes or identity in members.linked:
                self.update(state, **changes)
        self.records.retire_members(
            category, "keep" if disposition != "delete" else "delete", timestamp, members.saved
        )
