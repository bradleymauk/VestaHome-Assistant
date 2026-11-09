"""Transaction-local ownership and group-scoped naming over existing records."""

from .domain.connected_access import Resource
from .domain.connected_ownership import Ownership
from .domain.library import LibraryError
from .domain.library_names import mutable_board_identity
from .domain.rotation_sources import BLANK_SOURCE_ID
from .library_database import LibraryStorageError
from .library_records import LibraryRecords


class ConnectedRecords(LibraryRecords):
    def __init__(self, connection, generation):
        super().__init__(connection, generation)
        self.name_owner = None
        self.resolve_owner = lambda group: group
        self.owner_scope = lambda group: (group,)

    def ownership(self, identity):
        row = self.connection.execute(
            "SELECT owner_group,creator_computer,private,lineage FROM item_ownership WHERE id=?",
            (identity,),
        ).fetchone()
        if row is None:
            raise LibraryStorageError("invalid_library_store")
        try:
            if type(row[2]) is not int or row[2] not in (0, 1):
                raise ValueError()
            Ownership(row[0], row[1], bool(row[2]), row[3])
        except ValueError, TypeError:
            raise LibraryStorageError("invalid_library_store") from None
        return row

    def assign(self, item, owner, creator, private, lineage=None):
        self.connection.execute(
            "INSERT INTO item_ownership VALUES (?,?,?,?,?)",
            (item.id, owner, creator, int(private), lineage or item.id),
        )

    def transfer(self, item, owner, creator, lineage):
        """Start a new lineage while the original group retains its recovery archive."""
        self.connection.execute(
            "UPDATE item_ownership SET owner_group=?,creator_computer=?,lineage=? WHERE id=?",
            (owner, creator, lineage, item.id),
        )

    def resource(self, catalog, identity):
        if identity in catalog._ranks:
            state = catalog.get(identity)
            return Resource("CatalogOriginal", deleted=state.hidden, catalog_asset=identity)
        item = self.item(identity)
        owner, _creator, private, _lineage = self.ownership(identity)
        linked = catalog.linked(identity)
        return Resource(
            "LibraryItem",
            self.resolve_owner(owner),
            bool(private),
            item.trashed,
            linked.original_id if linked else None,
        )

    def name_exists(self, key, *, category=False, excluding=None):
        if category:
            return super().name_exists(key, category=True, excluding=excluding)
        if excluding is not None:
            original = self.connection.execute(
                "SELECT name_key FROM items WHERE id=?", (excluding,)
            ).fetchone()
            if original is not None and original[0] == key.encode("utf-8"):
                # Lossless future linking may retain duplicate titles. Editing
                # an existing ID without changing its name adds no collision.
                return False
        scope = self.owner_scope(self.name_owner)
        clauses = " OR ".join("o.owner_group IS ?" for _ in scope)
        return (
            self.connection.execute(
                "SELECT 1 FROM items i JOIN item_ownership o ON o.id=i.id "
                "WHERE i.device_type='Flagship' AND i.trashed=0 AND i.name_key=? AND ("
                + clauses
                + ") AND i.id!=? LIMIT 1",
                (key.encode("utf-8"), *scope, excluding or ""),
            ).fetchone()
            is not None
        )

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
        _owner, _creator, current, lineage = self.ownership(identity)
        if current == int(private):
            return item
        if private and not item.trashed:
            for (identity,) in self.connection.execute(
                "SELECT i.id FROM items i JOIN item_ownership o ON o.id=i.id "
                "WHERE o.lineage=? AND i.id=? AND i.trashed=1 AND o.private=0",
                (lineage, str(BLANK_SOURCE_ID)),
            ):
                mutable_board_identity(identity)
            # Sticky archive privacy: publication of the current version later
            # never declassifies these versions. Explicit release targets one ID.
            self.connection.execute(
                "UPDATE items SET revision=revision+1 WHERE id IN "
                "(SELECT o.id FROM item_ownership o JOIN items i ON i.id=o.id "
                "WHERE o.lineage=? AND o.private=0 AND i.trashed=1 AND i.id!=?)",
                (lineage, identity),
            )
            self.connection.execute(
                "UPDATE item_ownership SET private=1 WHERE lineage=? AND id IN (SELECT id FROM items WHERE trashed=1)",
                (lineage,),
            )
        self.connection.execute("UPDATE items SET revision=revision+1 WHERE id=?", (identity,))
        self.connection.execute(
            "UPDATE item_ownership SET private=? WHERE id=?", (int(private), identity)
        )
        if private:
            from .rotation_records import source_became_private

            source_became_private(self, identity, _owner)
        self.changed = True
        return self.item(identity)
