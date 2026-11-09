"""Schema-seven Library using existing transactions, logical mutations and receipts.

Every content operation requires current server-bound role authority. Inherited
legacy entry points cannot open a transaction without that authority.
"""

import hashlib
import json
from dataclasses import fields, replace

from . import library_catalog_pages, library_catalog_wire, library_receipts, library_wire
from .connected_library_authority import AccessContext
from .connected_library_commands import ConnectedCommands
from .connected_library_records import ConnectedRecords
from .connected_library_schema import SCHEMA_VERSION, initialize
from .domain.catalog_library import CatalogOverlay, CatalogReview
from .domain.connected_ownership import Ownership
from .domain.library import LibraryCategory, LibraryError, LibraryItem
from .domain.library_names import comparison_key, normalize_name
from .domain.message import LogicalMessage
from .gateway_approvals import ApprovalError
from .library_catalog_repository import CatalogRepository
from .library_database import LibraryStorageError


def fingerprint(actor, command, arguments):
    def encode(value):
        from .domain.hashtags import HashtagSet
        from .domain.rotation_json import to_data
        from .domain.rotations import BoardRotation

        if type(value) is BoardRotation:
            return to_data(value)

        if type(value) is HashtagSet:
            return {"tags": list(value.display)}
        if isinstance(value, LogicalMessage):
            return json.loads(value.to_json())
        if type(value) is CatalogReview:
            return {field.name: encode(getattr(value, field.name)) for field in fields(value)}
        if type(value) is dict:
            return {key: encode(part) for key, part in value.items()}
        if type(value) in (list, tuple):
            return [encode(part) for part in value]
        return value

    data = json.dumps(
        ["connected-library-v1", actor.digest.hex(), command, encode(arguments)],
        sort_keys=True,
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode()
    if len(data) > library_receipts.REQUEST_BYTES:
        raise LibraryError("operation_too_large")
    return hashlib.sha256(data).digest()


class ConnectedLibraryRepository(CatalogRepository):
    schema_version = SCHEMA_VERSION

    def _records(self, connection, generation):
        return ConnectedRecords(connection, generation)

    def create_fresh(self):
        """Explicit fresh-file operation only; never used as a startup fallback."""
        return self.database._create(
            lambda connection, identity: initialize(connection, self.text, identity),
            self._validate_connection,
        )

    def _invalidate_native_metadata(self, before_commit):
        """Trusted host-only invalidation; no wire command, role or content rewrite."""
        if not callable(before_commit):
            raise LibraryError("invalid_operation")

        def invalidate(catalog):
            if catalog.records.generation >= 2**63 - 1:
                raise LibraryStorageError("invalid_library_store")
            catalog.records.changed = True
            return catalog.records.generation + 1

        try:
            # Native registry changes have no client principal. Reuse the same
            # admitted transaction engine without fabricating a controller actor.
            return super()._transaction(invalidate, write=True, before_commit=before_commit)
        except ApprovalError:
            raise LibraryError("native_metadata_retired") from None

    def _transaction(
        self,
        operation,
        *,
        write=False,
        startup=False,
        recover=False,
        before_commit=None,
        access=None,
    ):
        if startup:
            return super()._transaction(operation, startup=True, recover=recover)
        if type(access) is not AccessContext or (write and not callable(before_commit)):
            raise LibraryError("connected_unauthorized")
        access.check()

        def commit():
            access.check()
            before_commit()

        try:
            result = super()._transaction(
                operation, write=write, before_commit=commit if write else None
            )
        except ApprovalError:
            raise LibraryError("connected_unauthorized") from None
        access.check()
        return result

    def prepare(self, access, command, arguments, generation, collection, *, before_commit):
        digest = fingerprint(access.actor, command, arguments)

        def operation(catalog):
            self._collection(catalog, collection)
            self._generation(catalog, generation)
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            warning = commands.admit(command, arguments)
            token = library_receipts.reserve(catalog.records, digest)
            catalog.connection.execute(
                "INSERT INTO connected_operations VALUES (?,?,?,?,?)",
                (token.sequence, access.actor.digest, access.revision, generation, int(warning)),
            )
            return token, warning

        return self._transaction(operation, write=True, before_commit=before_commit, access=access)

    @staticmethod
    def _collection(catalog, collection):
        actual = catalog.connection.execute("SELECT collection_id FROM collection").fetchone()[0]
        if collection != actual:
            raise LibraryError("connected_library_changed")

    @staticmethod
    def _generation(catalog, generation):
        if type(generation) is not int or generation != catalog.records.generation:
            raise LibraryError("stale_generation")

    @staticmethod
    def _original(catalog, access, token):
        digest, payload = library_receipts.lookup(catalog.records, token)
        row = catalog.connection.execute(
            "SELECT actor,policy_revision,generation,warning FROM connected_operations WHERE sequence=?",
            (token.sequence,),
        ).fetchone()
        if row is None or row[0] != access.actor.digest:
            raise LibraryError("connected_unauthorized")
        return digest, payload, row

    def execute(
        self,
        access,
        token,
        command,
        arguments,
        generation,
        collection,
        *,
        confirmed=False,
        before_commit,
    ):
        digest = fingerprint(access.actor, command, arguments)
        if type(confirmed) is not bool:
            raise LibraryError("invalid_operation")

        def operation(catalog):
            self._collection(catalog, collection)
            original, payload, row = self._original(catalog, access, token)
            if original != digest or row[2] != generation:
                raise LibraryError("operation_mismatch")
            if payload is not None:
                return library_receipts.decode_result(payload)
            if row[1] != access.revision:
                raise LibraryError("connected_policy_changed")
            self._generation(catalog, generation)
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            warning = commands.admit(command, arguments)
            if warning != bool(row[3]) or (warning and not confirmed):
                raise LibraryError("connected_confirmation_required")
            result = commands.execute(command, arguments)
            references = []
            from .domain.saved_rotation import SavedRotation

            for value in result if type(result) is tuple else (result,):
                if isinstance(value, (LibraryItem, LibraryCategory, SavedRotation)):
                    references.append((value.id, value.revision))
                elif type(value) is CatalogOverlay:
                    references.append((value.original_id, value.revision))
            payload = json.dumps(
                [
                    catalog.records.generation + int(catalog.records.changed),
                    references,
                    result if type(result) is int else None,
                ],
                separators=(",", ":"),
            )
            outcome = library_receipts.decode_result(payload)
            catalog.connection.execute(
                "UPDATE receipts SET result=? WHERE sequence=?", (payload, token.sequence)
            )
            return outcome

        return self._transaction(operation, write=True, before_commit=before_commit, access=access)

    def reconcile(self, access, token):
        def operation(catalog):
            _digest, payload, _row = self._original(catalog, access, token)
            return library_receipts.decode_result(payload) if payload is not None else None

        return self._transaction(operation, access=access)

    def query(self, access, request):
        return self._transaction(
            lambda catalog: self._query(catalog, access, request), access=access
        )

    @staticmethod
    def _metadata(catalog, identity):
        owner, creator, private, lineage = catalog.records.ownership(identity)
        return Ownership(owner, creator, bool(private), lineage).as_data()

    def _query(self, catalog, access, request):
        op = request["op"]
        if op.startswith("rotation_"):
            from .rotation_queries import query as rotation_query

            return rotation_query(catalog, access, request)
        if op.startswith("metadata_"):
            from .library_tag_queries import query as metadata_query

            return metadata_query(catalog, access, request)
        generation = str(catalog.records.generation)
        if op == "binding":
            return dict(
                collection=catalog.connection.execute(
                    "SELECT collection_id FROM collection"
                ).fetchone()[0]
            )
        if op == "policy":
            policy = dict(
                generation=generation,
                collection=catalog.connection.execute(
                    "SELECT collection_id FROM collection"
                ).fetchone()[0],
                policy_revision=str(access.revision),
                owned_merge=2,
                group=access.principal.group,
                role=None if access.actor.controller else access.principal.role,
                aliases=dict(access.aliases),
            )
            if request.get("category_permissions") == 1:
                from .domain.connected_access import Resource

                policy["manage_categories"] = (
                    access.decision("ManageCategories", Resource("SharedSettings")) == "Allowed"
                )
            return policy
        if op == "get":
            identity = request["identity"]
            if request.get("presentation", False):
                ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now).item(
                    identity, "View"
                )
            if identity in catalog._ranks:
                return library_catalog_wire.original(
                    (catalog.catalog.asset(identity), catalog.get(identity))
                )
            from .connected_board_deletions import read as read_deleter
            from .connected_board_savers import read
            from .domain.connected_access import evaluate

            linked = catalog.linked(identity)
            resource = catalog.records.resource(catalog, identity)
            # Ordinary reads need the same canonical owner as command admission.
            # Linking groups must not hide saver/deleter attribution from their
            # newly shared private records, including retained archive copies.
            resource = replace(resource, owner=access.owner(resource.owner))
            allowed = evaluate(access.principal, "View", resource)
            saver = read(catalog.connection, identity) if allowed == "Allowed" else None
            item = catalog.records.item(identity)
            return library_wire.item(item) | {
                "_last_saver": saver,
                "_deleter": read_deleter(catalog.connection, identity)
                if allowed == "Allowed" and item.trashed
                else None,
                "ownership": self._metadata(catalog, identity),
                "is_original": False,
                "catalog_asset_id": linked.original_id if linked else None,
            }
        if op == "get_category":
            category = catalog.records.category(request["identity"])
            return dict(id=category.id, name=category.name, revision=str(category.revision))
        if op == "get_original_variant":
            identity = request["identity"]
            ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now).item(
                identity, "View"
            )
            return library_catalog_wire.original(
                (catalog.catalog.asset(identity), catalog.get(identity)), request["color"]
            )
        if op == "deleted_originals":
            from .connected_library_projection import deleted_originals_visible

            entries = []
            if deleted_originals_visible(access):
                for asset in catalog.catalog.assets:
                    state = catalog.get(asset.identity)
                    if state.hidden and not state.purged:
                        entries.append(
                            dict(
                                id=asset.identity,
                                name=asset.name,
                                revision=str(state.revision),
                                category_id=state.category_id,
                                is_original=True,
                            )
                        )
            return dict(generation=generation, entries=entries)
        if op == "review_original":
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            commands.item(request["identity"], "Overwrite")
            return library_catalog_wire.review(
                commands.commands.review_original(request["identity"])
            )
        if op == "find_original":
            key = comparison_key(normalize_name(request["name"]))
            original = next(
                (asset for asset in catalog.catalog.assets if comparison_key(asset.name) == key),
                None,
            )
            if original is None:
                return None
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            commands.item(original.identity, "Overwrite")
            return library_catalog_wire.review(commands.commands.review_original(original.identity))
        if op == "find_name":
            key = comparison_key(normalize_name(request["name"])).encode()
            scope = access.owners(access.principal.group)
            rows = catalog.connection.execute(
                "SELECT i.id FROM items i JOIN item_ownership o ON o.id=i.id "
                "WHERE i.device_type='Flagship' AND i.trashed=0 AND i.name_key=? AND ("
                + " OR ".join("o.owner_group IS ?" for _ in scope)
                + ") ORDER BY i.id LIMIT 65",
                (key, *scope),
            ).fetchall()
            return dict(
                generation=generation, ids=[row[0] for row in rows[:64]], more=len(rows) > 64
            )
        if op == "categories":
            options = self._presentation(access, request)
            return library_wire.page(
                library_catalog_pages.categories(
                    catalog,
                    limit=request["limit"],
                    cursor=request["cursor"],
                    include_counts=True,
                    users_only=request.get("users_only", False),
                    **options,
                )
            )
        page = library_catalog_pages.items(
            catalog,
            category_id=request["category_id"],
            trashed=request["trashed"],
            limit=request["limit"],
            cursor=request["cursor"],
            include_details=request.get("include_details", request["trashed"]),
            users_only=request.get("users_only", False),
            recent=request.get("recent", False),
            backwards=request.get("backwards", False),
            **self._presentation(access, request),
        )
        result = library_catalog_wire.page(page)
        for entry in result["entries"]:
            entry["ownership"] = (
                None if entry["is_original"] else self._metadata(catalog, entry["id"])
            )
        return result

    @staticmethod
    def _presentation(access, request):
        if not request.get("presentation", False):
            return {}
        from .connected_library_projection import deleted_originals_visible, item_visibility

        return dict(
            visibility=item_visibility(access),
            show_deleted_originals=deleted_originals_visible(access),
        )
