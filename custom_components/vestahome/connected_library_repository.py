"""Schema-seven Library using existing transactions, logical mutations and receipts.

Every content operation requires current server-bound role authority. Inherited
legacy entry points cannot open a transaction without that authority.
"""

import hashlib
import json
from collections import deque
from dataclasses import fields, replace
from threading import Lock

from . import library_catalog_pages, library_catalog_wire, library_receipts, library_wire
from .connected_library_authority import AccessContext, ConnectedAuthority
from .connected_library_commands import ConnectedCommands
from .connected_library_records import ConnectedRecords
from .connected_library_schema import PRODUCT_SCHEMA_VERSION, SCHEMA_VERSION, initialize
from .domain.catalog_library import CatalogOverlay, CatalogReview
from .domain.connected_ownership import Ownership
from .domain.library import LibraryCategory, LibraryError, LibraryItem
from .domain.library_names import comparison_key, normalize_name
from .domain.message import LogicalMessage, NoteMessage
from .gateway_approvals import ApprovalError
from .library_catalog_repository import CatalogRepository
from .library_database import LibraryStorageError
from .library_read_timing import execution_stage, policy_stage, policy_trace

VERIFIED_REJECTIONS = frozenset(
    {"duplicate_category", "duplicate_name", "stale_generation", "stale_revision"}
)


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
        if isinstance(value, NoteMessage):
            return {"product": "Note", "frame": value.to_data()}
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


def is_connected_repository(repository):
    """Recognize the two supported role-bound owners without admitting arbitrary subclasses."""
    if type(repository) is ConnectedLibraryRepository:
        return True
    if not isinstance(repository, ConnectedLibraryRepository):
        return False
    from .connected_library_product_upgrade import ProductConnectedLibraryCandidate

    return type(repository) is ProductConnectedLibraryCandidate


class ConnectedLibraryRepository(CatalogRepository):
    schema_version = SCHEMA_VERSION
    operation_product = False
    peer_delta_generation_window = 128

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.peer_changes = deque(maxlen=self.peer_delta_generation_window)
        self.peer_changes_lock = Lock()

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

    def _native_rotation_transaction(self, operation, *, write, admission, before_commit=None):
        """Run native Rotation storage work while direct execution still owns the ledger."""

        def check():
            admission()
            if before_commit is not None:
                before_commit()

        admission()
        return super()._transaction(operation, write=write, before_commit=check if write else None)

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
        with execution_stage("entry_authority"):
            access.check()
        return self._run_authorized_transaction(
            operation, access, write=write, before_commit=before_commit
        )

    def _run_authorized_transaction(self, operation, access, *, write, before_commit):
        """Run immediately after a live policy check or fresh worker capture."""

        def commit():
            with execution_stage("commit_authority"):
                access.check()
                before_commit()

        try:
            result = super()._transaction(
                operation, write=write, before_commit=commit if write else None
            )
        except ApprovalError:
            raise LibraryError("connected_unauthorized") from None
        except LibraryError as error:
            if error.code in VERIFIED_REJECTIONS:
                # SQLite has rolled back. Recheck policy before reporting the conflict.
                access.check()
            raise
        with policy_stage("verification"):
            access.check()
        return result

    def prepare(
        self,
        authority,
        actor,
        command,
        arguments,
        generation,
        collection,
        *,
        before_commit,
        policy_revision=None,
    ):
        if type(authority) is not ConnectedAuthority or not callable(before_commit):
            raise LibraryError("connected_unauthorized")
        # A new capture is the entry check. Re-reading it before opening the
        # reservation transaction would repeat the same disk work.
        access = authority.capture(actor)
        if policy_revision is not None and access.revision != policy_revision:
            raise LibraryError("connected_policy_changed")
        digest = fingerprint(actor, command, arguments)

        def operation(catalog):
            self._collection(catalog, collection)
            self._generation(catalog, generation)
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            warning = commands.admit(command, arguments)
            token = library_receipts.reserve(catalog.records, digest)
            parameters = (
                token.sequence,
                access.actor.digest,
                access.revision,
                generation,
                int(warning),
            )
            if self.operation_product:
                catalog.connection.execute(
                    "INSERT INTO connected_operations VALUES (?,?,?,?,?,?)",
                    (*parameters, catalog.records.product_scope),
                )
            else:
                catalog.connection.execute(
                    "INSERT INTO connected_operations VALUES (?,?,?,?,?)", parameters
                )
            if (
                self.schema_version == PRODUCT_SCHEMA_VERSION
                and catalog.records.product_scope == "Note"
            ):
                catalog.connection.execute(
                    "INSERT INTO note_library_operations VALUES (?)", (token.sequence,)
                )
            return token, warning

        return self._run_authorized_transaction(
            operation, access, write=True, before_commit=before_commit
        )

    @staticmethod
    def _collection(catalog, collection):
        actual = catalog.connection.execute("SELECT collection_id FROM collection").fetchone()[0]
        if collection != actual:
            raise LibraryError("connected_library_changed")

    @staticmethod
    def _generation(catalog, generation):
        if type(generation) is not int or generation != catalog.records.generation:
            raise LibraryError("stale_generation")

    def _original(self, catalog, access, token):
        digest, payload = library_receipts.lookup(catalog.records, token)
        unified = self.operation_product
        fields = "actor,policy_revision,generation,warning" + (",product" if unified else "")
        row = catalog.connection.execute(
            f"SELECT {fields} FROM connected_operations WHERE sequence=?",
            (token.sequence,),
        ).fetchone()
        if row is None or row[0] != access.actor.digest:
            raise LibraryError("connected_unauthorized")
        if unified:
            if row[4] != catalog.records.product_scope:
                raise LibraryError("operation_mismatch")
            row = row[:4]
        elif catalog.records.products:
            note = catalog.connection.execute(
                "SELECT 1 FROM note_library_operations WHERE sequence=?", (token.sequence,)
            ).fetchone()
            if bool(note) != (catalog.records.product_scope == "Note"):
                raise LibraryError("operation_mismatch")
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
        include_category_delta=False,
    ):
        digest = fingerprint(access.actor, command, arguments)
        pending_change = None
        category_delta = None
        saved_delete_delta = include_category_delta and command == "delete_selected"
        omission_reason = None
        if type(confirmed) is not bool:
            raise LibraryError("invalid_operation")

        def operation(catalog):
            nonlocal pending_change, category_delta, omission_reason
            self._collection(catalog, collection)
            original, payload, row = self._original(catalog, access, token)
            if original != digest or row[2] != generation:
                raise LibraryError("operation_mismatch")
            if payload is not None:
                if saved_delete_delta:
                    omission_reason = "stored_receipt"
                return library_receipts.decode_result(payload)
            if row[1] != access.revision:
                raise LibraryError("connected_policy_changed")
            self._generation(catalog, generation)
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            with execution_stage("authorization"):
                warning = commands.admit(command, arguments)
            if warning != bool(row[3]) or (warning and not confirmed):
                raise LibraryError("connected_confirmation_required")
            from .connected_library_delta import (
                capture_board_delete_rotations,
                delete_changes_only_target,
            )

            single_board = False
            delete_rotations = None
            rotation_counts = None
            removals = None
            restores = None
            saved_delete_rotations = ()
            if include_category_delta and command == "rotation_purge_selected":
                removals = arguments["targets"]
            elif include_category_delta and command == "purge_selected":
                identities = arguments["identities"]
                if all(
                    identity not in catalog._ranks and delete_changes_only_target(catalog, identity)
                    for identity in identities
                ):
                    removals = tuple(
                        {"identity": identity, "revision": catalog.records.item(identity).revision}
                        for identity in identities
                    )
            elif include_category_delta and command == "restore_selected":
                from .connected_library_delta import capture_board_restores

                with execution_stage("delta_capture"):
                    restores = capture_board_restores(catalog, arguments["identities"])
            elif saved_delete_delta:
                from .connected_library_delta import capture_saved_board_deletes

                with execution_stage("delta_capture"):
                    restores, saved_delete_rotations, omission_reason = capture_saved_board_deletes(
                        catalog, arguments["identities"]
                    )
            elif include_category_delta and command in {
                "rotation_restore_selected",
                "rotation_delete_selected",
            }:
                restores = tuple(
                    (row["identity"], row["revision"] + 1) for row in arguments["targets"]
                )
            if include_category_delta and command == "set_privacy":
                from .connected_library_delta import privacy_changes_only_target

                single_board = privacy_changes_only_target(catalog, arguments)
            elif include_category_delta and command == "delete":
                delete_rotations = capture_board_delete_rotations(catalog, arguments["identity"])
            elif include_category_delta and command in {"restore", "rename", "purge", "set_tags"}:
                single_board = (
                    delete_changes_only_target(catalog, arguments["identity"])
                    if command == "purge"
                    else catalog.linked(arguments["identity"]) is None
                )
            elif include_category_delta and command == "rotation_delete_category":
                identity = arguments["identity"]
                rotation_counts = catalog.connection.execute(
                    "SELECT (SELECT count(*) FROM rotation_categories WHERE parent_id=?), "
                    "(SELECT count(*) FROM rotations WHERE category_id=?)",
                    (identity, identity),
                ).fetchone()
            elif include_category_delta and command == "delete_category":
                single_board = arguments["disposition"] == "keep" and not any(
                    catalog.get(asset.identity).category_id == arguments["identity"]
                    or (
                        (replacement := catalog.get(asset.identity).replacement_id) is not None
                        and catalog.connection.execute(
                            "SELECT 1 FROM items WHERE id=? AND category_id=? AND trashed=0",
                            (replacement, arguments["identity"]),
                        ).fetchone()
                        is not None
                    )
                    for asset in catalog.catalog.assets
                )
                if single_board and catalog.records.products:
                    # The receipt covers both products. A product-scoped baseline
                    # cannot prove the mixed affected count.
                    single_board = (
                        catalog.connection.execute(
                            "SELECT 1 FROM main.items WHERE category_id=? AND trashed=0 "
                            "AND device_type<>? LIMIT 1",
                            (arguments["identity"], catalog.records.product_scope),
                        ).fetchone()
                        is None
                    )
            # Renaming a replacement can remove its link and restore the bundled
            # original. Capture isolation before mutation so those side effects
            # cannot be mistaken for a single-record peer change afterward.
            peer_isolated = command not in {"move", "rename", "edit", "set_tags"} or (
                catalog.linked(arguments["identity"]) is None
            )
            with execution_stage("mutation"):
                result = commands.execute(command, arguments)
            references = []
            from .domain.saved_rotation import SavedRotation

            for value in result if type(result) is tuple else (result,):
                if isinstance(value, (LibraryItem, LibraryCategory, SavedRotation)):
                    references.append((value.id, value.revision))
                elif type(value) is CatalogOverlay:
                    references.append((value.original_id, value.revision))
            with execution_stage("receipt_encode"):
                payload = json.dumps(
                    [
                        catalog.records.generation + int(catalog.records.changed),
                        references,
                        result if type(result) is int else None,
                    ],
                    separators=(",", ":"),
                )
                outcome = library_receipts.decode_result(payload)
            if outcome.generation == generation + 1:
                from .connected_library_delta import retain_peer_change

                with execution_stage("peer_change"):
                    pending_change = retain_peer_change(
                        catalog, token, command, arguments, outcome, isolated=peer_isolated
                    )
            with execution_stage("receipt_persist"):
                catalog.connection.execute(
                    "UPDATE receipts SET result=? WHERE sequence=?", (payload, token.sequence)
                )
            if include_category_delta and outcome.generation == generation + 1:
                from .connected_library_delta import (
                    project_board_delete,
                    project_category,
                    project_category_edit,
                    project_privacy,
                    project_removals,
                    project_restores,
                    project_rotation,
                    project_rotation_category,
                )

                if removals is not None:
                    category_delta = project_removals(
                        access, collection, generation, outcome, removals
                    )
                elif restores is not None:
                    with execution_stage("delta_projection"):
                        category_delta = project_restores(
                            self,
                            catalog,
                            access,
                            collection,
                            generation,
                            outcome,
                            command,
                            restores,
                            rotations=saved_delete_rotations,
                        )
                elif command == "add_category":
                    category_delta = project_category(
                        catalog, access, collection, generation, outcome
                    )
                elif (
                    delete_rotations is not None
                    or single_board
                    and command
                    in {
                        "restore",
                        "rename",
                        "set_tags",
                    }
                ):
                    category_delta = project_board_delete(
                        self,
                        catalog,
                        access,
                        collection,
                        generation,
                        outcome,
                        command,
                        rotations=delete_rotations or (),
                    )
                elif command == "set_privacy" and single_board:
                    category_delta = project_privacy(
                        access, collection, generation, outcome, arguments
                    )
                elif command in {
                    "rotation_save",
                    "rotation_move",
                    "rotation_delete",
                    "rotation_restore",
                    "rotation_set_tags",
                }:
                    category_delta = project_rotation(
                        catalog, access, collection, generation, outcome
                    )
                    # A replacement with different content also returns its archived definition.
                    if (
                        command in {"rotation_save", "rotation_move"}
                        and category_delta is not None
                        and arguments["revision"] > 0
                        and len(references) == 1
                    ):
                        category_delta["definition_unchanged"] = True
                elif command == "rotation_add_category":
                    category_delta = project_rotation_category(
                        catalog, access, collection, generation, outcome, arguments
                    )
                elif (
                    command
                    in {
                        "rename_category",
                        "delete_category",
                        "rotation_update_category",
                        "rotation_delete_category",
                        "rotation_purge",
                    }
                    or command == "purge"
                    and single_board
                ):
                    category_delta = project_category_edit(
                        catalog,
                        access,
                        collection,
                        generation,
                        outcome,
                        command,
                        arguments,
                        single_board,
                        rotation_counts,
                    )
            return outcome

        outcome = self._transaction(
            operation, write=True, before_commit=before_commit, access=access
        )
        if (self.operation_product or self.schema_version == PRODUCT_SCHEMA_VERSION) and (
            outcome.generation == generation + 1
            and command
            in {
                "add_category",
                "rename_category",
                "delete_category",
                "reorder_categories",
                "move_to_new_category",
                "move_graphic_to_new_category",
            }
        ):
            from .refresh_changes import changed

            changed(self, "note_library")
        if pending_change is not None:
            with self.peer_changes_lock:
                self.peer_changes.append(pending_change)
        if saved_delete_delta and category_delta is None:
            from .connected_library_delta import log_saved_delete_delta_omission

            if omission_reason is None:
                omission_reason = (
                    "projection_unverified"
                    if outcome.generation == generation + 1
                    else "generation_not_consecutive"
                )
            log_saved_delete_delta_omission(omission_reason)
        return (outcome, category_delta) if include_category_delta else outcome

    def reconcile(self, access, token):
        def operation(catalog):
            _digest, payload, _row = self._original(catalog, access, token)
            return library_receipts.decode_result(payload) if payload is not None else None

        return self._transaction(operation, access=access)

    def current_policy(self, authority, actor, request):
        """Capture policy immediately before SQL and verify it again before delivery.

        Unlike a retained AccessContext, this capture has not crossed any work
        boundary. Reuse the same fresh-capture transaction path as Prepare;
        never reuse the authority result across requests or transactions.
        """
        if request.get("op") != "policy":
            raise LibraryError("invalid_operation")
        with policy_trace():
            with policy_stage("authority_capture"):
                access = authority.capture(actor)

            def query(catalog):
                with policy_stage("query"):
                    return self._query(catalog, access, request)

            return self._run_authorized_transaction(query, access, write=False, before_commit=None)

    def query(self, access, request):
        def read(catalog):
            if request["op"] == "get":
                with catalog.records.board_detail_read_scope():
                    return self._query(catalog, access, request)
            return self._query(catalog, access, request)

        if request.get("product") == "Note":
            scope = getattr(self, "note_scope", None)
            if not callable(scope):
                raise LibraryError("unsupported_connected_library")
            with scope():
                return self._transaction(read, access=access)
        return self._transaction(read, access=access)

    def _board_details(self, catalog, access, identities, generation):
        from .connected_board_deletions import read_many as read_deleters
        from .connected_board_savers import read_many as read_savers

        with catalog.records.board_detail_read_scope():
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            # Finish every member's admission before reading any attribution.
            resources = {identity: commands.item(identity, "View") for identity in identities}
            saved = [
                identity
                for identity, resource in resources.items()
                if resource.kind == "LibraryItem"
            ]
            deleted = [identity for identity in saved if resources[identity].deleted]
            savers = read_savers(catalog.connection, saved)
            deleters = read_deleters(catalog.connection, deleted)
            return dict(
                generation=generation,
                entries=[
                    self._board_detail(
                        catalog,
                        access,
                        identity,
                        resources[identity],
                        (savers.get(identity), deleters.get(identity)),
                    )
                    for identity in identities
                ],
            )

    def _board_detail(self, catalog, access, identity, resource, attribution=None):
        if identity in catalog._ranks:
            return library_catalog_wire.original(
                (catalog.catalog.asset(identity), catalog.get(identity))
            )
        from .connected_board_deletions import read as read_deleter
        from .connected_board_savers import read
        from .domain.connected_access import evaluate

        if resource is None:
            resource = catalog.records.resource(catalog, identity)
        # Group linking must retain scalar saver/deleter display semantics.
        resource = replace(resource, owner=access.owner(resource.owner))
        allowed = evaluate(access.principal, "View", resource) == "Allowed"
        item = catalog.records.item(identity)
        if attribution is None:
            saver = read(catalog.connection, identity) if allowed else None
            deleter = (
                read_deleter(catalog.connection, identity) if allowed and item.trashed else None
            )
        else:
            saver, deleter = attribution if allowed else (None, None)
        return library_wire.item(item) | {
            "_last_saver": saver,
            "_deleter": deleter,
            "ownership": self._metadata(catalog, identity),
            "is_original": False,
            "catalog_asset_id": resource.catalog_asset,
        }

    @staticmethod
    def _metadata(catalog, identity):
        owner, creator, private, lineage = catalog.records.ownership(identity)
        return Ownership(owner, creator, bool(private), lineage).as_data()

    def _query(self, catalog, access, request):
        op = request["op"]
        observation = self._board_observation(catalog, access, request) if op == "items" else None
        if request.get("product") == "Note" and op in {"categories", "items"}:
            from .connected_library_product_reads import read_page

            result = read_page(catalog, access, request)
            self._attach_item_categories(catalog, access, request, result)
            if observation:
                result["observation"] = observation
            return result
        if op == "library_peer_delta":
            from .connected_library_delta import peer_delta

            return {"delta": peer_delta(self, catalog, access, request)}
        if op.startswith("rotation_"):
            from .rotation_queries import query as rotation_query

            result = rotation_query(catalog, access, request)
            if "observation_policy_revision" in request:
                from .connected_library_delta import move_floors

                result["move_floors"] = move_floors(self, catalog.records.generation)
            return result
        if op.startswith("metadata_"):
            from .library_tag_queries import query as metadata_query

            return metadata_query(catalog, access, request)
        generation = str(catalog.records.generation)
        if op == "library_metadata":
            from .library_tag_queries import download_metadata

            self._collection(catalog, request["collection"])
            self._generation(catalog, request["generation"])
            return download_metadata(catalog, access, request["collection"])
        if op == "board_category_counts":
            from .connected_library_projection import item_visibility

            if request["policy_revision"] != access.revision:
                raise LibraryError("connected_unauthorized")
            collection = catalog.connection.execute(
                "SELECT collection_id FROM collection"
            ).fetchone()[0]
            if request["collection"] != collection:
                raise LibraryError("connected_unauthorized")
            counts = library_catalog_pages.active_category_counts(catalog, item_visibility(access))
            return dict(
                collection=collection,
                policy_revision=str(access.revision),
                generation=generation,
                **counts,
            )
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
            if access.actor.controller:
                from .connected_library_delta import move_floors

                policy["move_floors"] = move_floors(self, catalog.records.generation)
            if request.get("category_permissions") == 1:
                from .domain.connected_access import Resource

                policy["manage_categories"] = (
                    access.decision("ManageCategories", Resource("SharedSettings")) == "Allowed"
                )
            return policy
        if op == "get_boards":
            if request["generation"] != catalog.records.generation:
                raise LibraryError("stale_generation")
            return self._board_details(catalog, access, request["identities"], generation)
        if op == "get":
            identity = request["identity"]
            resource = None
            if catalog.records.product_scope == "Note" or request.get("presentation", False):
                resource = ConnectedCommands(
                    catalog, access, new_id=self.new_id, now=self.now
                ).item(identity, "View")
            return self._board_detail(catalog, access, identity, resource)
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
                "WHERE i.device_type=? AND i.trashed=0 AND i.name_key=? AND ("
                + " OR ".join("o.owner_group IS ?" for _ in scope)
                + ") ORDER BY i.id LIMIT 65",
                (request.get("product", "Flagship"), key, *scope),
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
        if observation:
            result["observation"] = observation
            if request["trashed"]:
                result["deleted_originals"] = self._query(
                    catalog, access, {"op": "deleted_originals"}
                )
        for entry in result["entries"]:
            entry["ownership"] = (
                None if entry["is_original"] else self._metadata(catalog, entry["id"])
            )
            if request.get("include_permissions", False):
                from .connected_library_projection import board_lifecycle_permissions

                linked = None if entry["is_original"] else catalog.linked(entry["id"])
                entry.update(
                    board_lifecycle_permissions(
                        access,
                        entry["id"],
                        deleted=request["trashed"],
                        ownership=entry["ownership"],
                        linked=linked.original_id if linked else None,
                    )
                )
        self._attach_item_categories(catalog, access, request, result)
        if count := request.get("preview_count"):
            from .domain.connected_access import COLOR_FIELD

            identities = [
                entry["id"]
                for entry in result["entries"]
                if not request.get("rotation_sources") or entry["id"] != COLOR_FIELD
            ][:count]
            result["previews"] = (
                self._board_details(catalog, access, identities, generation)["entries"]
                if identities
                else []
            )
        if request.get("rotation_sources"):
            from .rotation_queries import blank_source_projection

            blank = blank_source_projection(catalog)
            if blank["generation"] != result["generation"]:
                raise LibraryError("stale_generation")
            result["rotation_blank"] = blank
        return result

    @staticmethod
    def _board_observation(catalog, access, request):
        observation = request.get("observation")
        if not observation:
            return None
        collection = catalog.connection.execute("SELECT collection_id FROM collection").fetchone()[
            0
        ]
        if (
            observation["collection"] != collection
            or observation["policy_revision"] != access.revision
        ):
            raise LibraryError("connected_unauthorized")
        return dict(collection=collection, policy_revision=str(access.revision))

    def _attach_item_categories(self, catalog, access, request, items):
        if not request.get("include_categories"):
            return
        query = dict(
            op="categories",
            limit=64,
            cursor=None,
            presentation=request.get("presentation", False),
            users_only=request.get("users_only", False),
        )
        if request.get("product") == "Note":
            query = dict(op="categories", limit=64, cursor=None, product="Note")
        result = self._query(catalog, access, query)
        if result["generation"] != items["generation"]:
            raise LibraryError("stale_generation")
        items["category_page"] = result
        if (request.get("observation") or request.get("product") == "Note") and result[
            "next_cursor"
        ]:
            # Keep the common two-page rail in the same snapshot as its rows.
            from .library_wire import _cursor

            query["cursor"] = _cursor(
                result["next_cursor"],
                ("categories", "catalog-categories", "catalog-user-categories"),
                product="Note" if request.get("product") == "Note" else None,
            )
            second = self._query(catalog, access, query)
            if not second["next_cursor"]:
                result["entries"].extend(second["entries"])
                result["next_cursor"] = None

    @staticmethod
    def _presentation(access, request):
        if not request.get("presentation", False):
            return {}
        from .connected_library_projection import deleted_originals_visible, item_visibility

        return dict(
            visibility=item_visibility(access),
            show_deleted_originals=deleted_originals_visible(access),
        )
