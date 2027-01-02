"""Transaction-local ownership and group-scoped naming over existing records."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import batched

from .domain.connected_access import Resource
from .domain.connected_ownership import Ownership
from .domain.library import LibraryError
from .domain.library_names import comparison_key, mutable_board_identity
from .domain.rotation_sources import BLANK_SOURCE_ID
from .library_database import LibraryStorageError
from .library_records import (
    ITEM_METADATA_COLUMNS,
    LibraryRecords,
    _name_probe_keys,
    category_metadata_fields,
    item_metadata_fields,
)

_EDIT_COLUMNS = ",".join(f"i.{name}" for name in ITEM_METADATA_COLUMNS.split(","))


@dataclass(frozen=True, slots=True, repr=False)
class _BoardEdit:
    metadata: dict
    category: tuple
    ownership: Ownership
    original_id: str | None
    generation: int
    saver: tuple | None


@dataclass(slots=True, repr=False)
class _BoardReads:
    editing: bool = False
    target: _BoardEdit | None = None
    items: dict = field(default_factory=dict)
    owners: dict = field(default_factory=dict)
    categories: dict = field(default_factory=dict)


class ConnectedRecords(LibraryRecords):
    def __init__(self, connection, generation, *, products=False):
        super().__init__(connection, generation, products=products)
        self.product_scope = "Flagship"
        self.shared_categories_changed = False
        self.name_owner = None
        self.resolve_owner = lambda group: group
        self.owner_scope = lambda group: (group,)
        self._detail_read_cache = None
        self._mutation_read_cache = None
        self.shared_category = None

    @contextmanager
    def shared_category_scope(self, identity):
        """Admit members of one shared category while processing its retirement."""
        if not self.products:
            yield
            return
        self.shared_category = identity
        try:
            yield
        finally:
            self.shared_category = None

    @contextmanager
    def board_mutation_read_scope(self, *, edit=False):
        """Reuse one target's reads only until any SQL change in this transaction."""
        if (
            self._detail_read_cache is not None
            or self._mutation_read_cache is not None
            or not self.connection.in_transaction
        ):
            raise LibraryStorageError("invalid_library_store")
        self._mutation_read_cache = (self.connection.total_changes, _BoardReads(editing=edit))
        try:
            yield
        finally:
            self._mutation_read_cache = None

    def _board_read_cache(self):
        if self._mutation_read_cache is not None:
            epoch, cache = self._mutation_read_cache
            if epoch != self.connection.total_changes or not self.connection.in_transaction:
                # Retire permanently after the first SQL change. Rewarming here
                # could retain a row later undone by ROLLBACK TO SAVEPOINT.
                cache = None
                self._mutation_read_cache = (self.connection.total_changes, cache)
            return cache
        return self._detail_read_cache

    @contextmanager
    def board_detail_read_scope(self):
        """Reuse validated immutable values only within one bounded read transaction."""
        if self._detail_read_cache is not None or self._mutation_read_cache is not None:
            raise LibraryStorageError("invalid_library_store")
        self._detail_read_cache = _BoardReads()
        try:
            yield
        finally:
            self._detail_read_cache = None

    def item(self, identity):
        cache = self._board_read_cache()
        if cache is None:
            return super().item(identity)
        items = cache.items
        if identity not in items:
            items[identity] = super().item(identity)
        return items[identity]

    def category_state(self, identity):
        cache = self._board_read_cache()
        if cache is None:
            return super().category_state(identity)
        categories = cache.categories
        if identity not in categories:
            categories[identity] = super().category_state(identity)
        return categories[identity]

    def ownership(self, identity) -> Ownership:
        cache = self._board_read_cache()
        if cache is not None and identity in cache.owners:
            return cache.owners[identity]
        row = self.connection.execute(
            "SELECT owner_group,creator_computer,private,lineage FROM item_ownership WHERE id=?",
            (identity,),
        ).fetchone()
        owner = self._validated_ownership(row)
        if cache is not None:
            cache.owners[identity] = owner
        return owner

    @property
    def reviewed_edit(self):
        cache = self._board_read_cache()
        return cache.target if cache is not None else None

    def item_metadata(self, identity):
        cache = self._board_read_cache()
        if cache is None or not cache.editing:
            return super().item_metadata(identity)
        if cache.target is None:
            target = self.read_board_edit(identity)
            cache.target = target
            cache.owners[identity] = target.ownership
            cache.categories[target.metadata["category_id"]] = target.category
        if identity != cache.target.metadata["id"]:
            return super().item_metadata(identity)
        # Wire projection removes order and adds flags. Never mutate the reviewed facts.
        return cache.target.metadata.copy()

    def read_board_edit(self, identity, *, presentation=False):
        """Read current, product-scoped policy and edit evidence without reading a frame."""
        saver = "s.actor,s.saved_utc" if presentation else "NULL,NULL"
        join = " LEFT JOIN connected_board_savers s ON s.id=i.id" if presentation else ""
        row = self.connection.execute(
            f"SELECT {_EDIT_COLUMNS},c.id,c.name,c.revision,c.position,c.active,c.name_key,"
            "o.owner_group,o.creator_computer,o.private,o.lineage,a.id,"
            f"(SELECT generation FROM collection WHERE singleton=1),{saver} "
            "FROM main.items i LEFT JOIN categories c ON c.id=i.category_id "
            "LEFT JOIN main.item_ownership o ON o.id=i.id "
            "LEFT JOIN catalog_overlays a ON a.replacement_id=i.id"
            f"{join} WHERE i.id=? AND i.device_type=?",
            (identity, self.product_scope),
        ).fetchone()
        if row is None:
            self._missing_item(identity)
        item = item_metadata_fields(row[:11], products=self.products)
        if row[11] is None:
            raise LibraryError("category_missing")
        category = category_metadata_fields(row[11:17])
        ownership = self._validated_ownership(row[17:21])
        if type(self.generation) is not int or self.generation != row[22]:
            raise LibraryError("stale_generation")
        return _BoardEdit(
            item, category, ownership, row[21], row[22], row[23:] if row[23] is not None else None
        )

    def page_ownership(self, identities):
        """Read ownership for one already-admitted page in its transaction."""
        identities = tuple(identities)
        if not identities:
            return {}
        placeholders = ",".join("?" for _ in identities)
        rows = self.connection.execute(
            f"SELECT id,owner_group,creator_computer,private,lineage "
            f"FROM item_ownership WHERE id IN ({placeholders})",
            identities,
        )
        result = {row[0]: self._validated_ownership(row[1:]) for row in rows}
        if result.keys() != set(identities):
            raise LibraryStorageError("invalid_library_store")
        return result

    def active_rotation_sources(self, identities, product):
        """Read only ownership, in bounded sets scoped independently of the worker view."""
        for batch in batched(identities, 128, strict=False):
            marks = ",".join("?" for _ in batch)
            rows = self.connection.execute(
                "SELECT i.id,o.owner_group,o.creator_computer,o.private,o.lineage "
                "FROM main.items i LEFT JOIN main.item_ownership o ON o.id=i.id "
                f"WHERE i.id IN ({marks}) AND i.device_type=? AND i.trashed=0",
                (*batch, product),
            )
            by_id = {row[0]: row[1:] for row in rows}
            for identity in batch:
                if identity not in by_id:
                    raise LibraryError("unavailable_rotation_source")
                yield self._validated_ownership(by_id[identity])

    @staticmethod
    def _validated_ownership(row):
        if row is None:
            raise LibraryStorageError("invalid_library_store")
        try:
            if type(row[2]) is not int or row[2] not in (0, 1):
                raise ValueError()
            return Ownership(row[0], row[1], bool(row[2]), row[3])
        except ValueError, TypeError:
            raise LibraryStorageError("invalid_library_store") from None

    def assign(self, item, ownership: Ownership):
        self.connection.execute(
            "INSERT INTO main.item_ownership VALUES (?,?,?,?,?)",
            (
                item.id,
                ownership.owner_group,
                ownership.creator_computer,
                int(ownership.private),
                ownership.lineage,
            ),
        )

    def transfer(self, item, owner, creator, lineage):
        """Start a new lineage while the original group retains its recovery archive."""
        self.connection.execute(
            "UPDATE main.item_ownership SET owner_group=?,creator_computer=?,lineage=? WHERE id=?",
            (owner, creator, lineage, item.id),
        )

    def resource(self, catalog, identity):
        if identity in catalog._ranks:
            state = catalog.get(identity)
            return Resource("CatalogOriginal", deleted=state.hidden, catalog_asset=identity)
        return self._item_resource(catalog, identity, self.item(identity).trashed)

    def board_admission(self, catalog, identity):
        """Read policy facts and exact revision without decoding a saved frame."""
        resource, detail = self.board_metadata(catalog, identity)
        return resource, detail["revision"]

    def board_metadata(self, catalog, identity):
        """Read the authorization resource and metadata from the same exact record."""
        if identity in catalog._ranks:
            if self.product_scope == "Note" and not catalog.note_color_field:
                raise LibraryError("item_missing")
            state = catalog.get(identity, metadata_only=True)
            resource = Resource("CatalogOriginal", deleted=state.hidden, catalog_asset=identity)
            return resource, {
                "id": identity,
                "name": catalog.catalog.asset(identity).name,
                "category_id": state.category_id,
                "revision": state.revision,
                "device_type": self.product_scope,
                "is_original": True,
                "hidden": state.hidden,
                "purged": state.purged,
                "replacement_id": state.replacement_id,
            }
        metadata = self.item_metadata(identity)
        if (
            metadata["device_type"] != self.product_scope
            and metadata["category_id"] != self.shared_category
        ):
            raise LibraryError("item_missing")
        metadata.pop("order")
        metadata["is_original"] = False
        return self._item_resource(
            catalog, identity, metadata["trashed"], metadata_only=True
        ), metadata

    def _item_resource(self, catalog, identity, trashed, *, metadata_only=False):
        ownership = self.ownership(identity)
        linked = catalog.linked(identity, metadata_only=metadata_only)
        return self.saved_resource(ownership, trashed, linked.original_id if linked else None)

    def saved_resource(self, ownership: Ownership, trashed, original_id):
        return Resource(
            "LibraryItem",
            self.resolve_owner(ownership.owner_group),
            ownership.private,
            trashed,
            original_id,
        )

    def find_active_board_names(self, product, key, owners, *, limit, excluding=""):
        """Use the same product and owner namespace as the mutation collision check."""
        if product != "Flagship" and not (self.products and product == "Note"):
            raise LibraryError("invalid_product")
        if not owners:
            return []
        owner_clause = " OR ".join("o.owner_group IS ?" for _ in owners)
        return self.connection.execute(
            "SELECT i.id FROM items i JOIN item_ownership o ON o.id=i.id "
            f"WHERE i.device_type=? AND i.trashed=0 AND i.name_key=? AND ({owner_clause}) "
            "AND i.id!=? ORDER BY i.id LIMIT ?",
            (product, key, *owners, excluding, limit),
        ).fetchall()

    def name_exists(self, key, *, category=False, excluding=None, product="Flagship"):
        if product != "Flagship" and not (self.products and product == "Note"):
            raise LibraryError("invalid_product")
        if category:
            return super().name_exists(key, category=True, excluding=excluding)
        if excluding is not None:
            reviewed = self.reviewed_edit
            if reviewed is not None and reviewed.metadata["id"] == excluding:
                unchanged = comparison_key(reviewed.metadata["name"]) == key
            else:
                original = self.connection.execute(
                    "SELECT name_key FROM items WHERE id=?", (excluding,)
                ).fetchone()
                unchanged = original is not None and original[0] == key.encode("utf-8")
            if unchanged:
                # Lossless future linking may retain duplicate titles. Editing
                # an existing ID without changing its name adds no collision.
                return False
        return bool(
            self.find_active_board_names(
                product,
                key.encode("utf-8"),
                self.owner_scope(self.name_owner),
                excluding=excluding or "",
                limit=1,
            )
        )

    @property
    def name_namespace(self):
        return tuple(self.owner_scope(self.name_owner))

    def existing_name_keys(self, keys, product):
        """Use the same alias-aware target namespace as scalar name admission."""
        lookup = _name_probe_keys(keys)
        scope = self.owner_scope(self.name_owner)
        rows = self.connection.execute(
            "SELECT DISTINCT i.name_key FROM items i JOIN item_ownership o ON o.id=i.id "
            "WHERE i.device_type=? AND i.trashed=0 AND i.name_key IN ("
            + ",".join("?" for _ in lookup)
            + ") AND ("
            + " OR ".join("o.owner_group IS ?" for _ in scope)
            + ")",
            (product, *lookup, *scope),
        ).fetchall()
        return frozenset(lookup[row[0]] for row in rows)

    def namespace_count(self, *, category=False):
        if category:
            return super().namespace_count(category=True)
        scope = self.owner_scope(self.name_owner)
        return self.connection.execute(
            "SELECT count(*) FROM items i JOIN item_ownership o ON o.id=i.id "
            "WHERE i.trashed=0 AND (" + " OR ".join("o.owner_group IS ?" for _ in scope) + ")",
            scope,
        ).fetchone()[0]

    def set_privacy(self, identity, revision, private):
        mutable_board_identity(identity)
        item = self.item(identity)
        if type(revision) is not int or revision != item.revision:
            raise LibraryError("stale_revision")
        if type(private) is not bool:
            raise LibraryError("invalid_operation")
        ownership = self.ownership(identity)
        if ownership.private == private:
            return item
        if private and not item.trashed:
            lineage = ownership.lineage
            for (identity,) in self.connection.execute(
                "SELECT i.id FROM items i JOIN item_ownership o ON o.id=i.id "
                "WHERE o.lineage=? AND i.id=? AND i.trashed=1 AND o.private=0",
                (lineage, str(BLANK_SOURCE_ID)),
            ):
                mutable_board_identity(identity)
            # Sticky archive privacy: publication of the current version later
            # never declassifies these versions. Explicit release targets one ID.
            self.connection.execute(
                "UPDATE main.items SET revision=revision+1 WHERE id IN "
                "(SELECT o.id FROM item_ownership o JOIN items i ON i.id=o.id "
                "WHERE o.lineage=? AND o.private=0 AND i.trashed=1 AND i.id!=?)",
                (lineage, identity),
            )
            self.connection.execute(
                "UPDATE main.item_ownership SET private=1 WHERE lineage=? AND id IN (SELECT id FROM items WHERE trashed=1)",
                (lineage,),
            )
        self.connection.execute("UPDATE main.items SET revision=revision+1 WHERE id=?", (identity,))
        self.connection.execute(
            "UPDATE main.item_ownership SET private=? WHERE id=?", (int(private), identity)
        )
        if private:
            from .rotation_records import source_became_private

            source_became_private(self, identity, ownership.owner_group)
        self.changed = True
        return self.item(identity)
