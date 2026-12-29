"""Role-bound Library using product-scoped transactions and receipts.

Every content operation requires current server-bound role authority.
"""

import hashlib
import json
import sqlite3
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import fields, replace
from threading import Lock

from . import library_catalog_wire, library_receipts, library_wire
from .connected_library_authority import AccessContext, ConnectedAuthority
from .connected_library_commands import BOARD_METADATA_EDITS, ConnectedCommands
from .connected_library_records import ConnectedRecords
from .connected_library_schema import initialize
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

_product_scope = ContextVar("connected_library_product_scope", default="Flagship")


class DirectRejection(LibraryError):
    """Only failures from the operation before COMMIT can certify a refusal."""


def _protect_product_writes(connection, product, *, edit_only=False):
    # The view scopes every unqualified read, including mutation reviews and
    # deltas. Main-table writes keep native SQL semantics and have a separate
    # guard for bulk statements and shared categories.
    for table, predicate in (
        ("items", "{row}.device_type<>'" + product + "'"),
        (
            "item_ownership",
            "EXISTS (SELECT 1 FROM main.items i WHERE i.id={row}.id AND i.device_type<>'"
            + product
            + "')",
        ),
    ):
        for action, rows in (
            ("INSERT", ("NEW",)),
            ("UPDATE", ("OLD", "NEW")),
            ("DELETE", ("OLD",)),
        ):
            if edit_only and (table != "items" or action != "UPDATE"):
                continue
            condition = " OR ".join(predicate.format(row=row) for row in rows)
            if table == "items" and action == "UPDATE":
                condition = (
                    f"({condition}) AND (OLD.category_id IS NOT shared_category() "
                    "OR OLD.device_type<>NEW.device_type)"
                )
            connection.execute(
                f"CREATE TEMP TRIGGER protect_{table}_{action} BEFORE {action} ON main.{table} "
                f"WHEN {condition} BEGIN SELECT RAISE(ABORT,'library_product_boundary'); END"
            )
    if edit_only:
        return
    connection.execute(
        "CREATE TEMP TRIGGER protect_product_category "
        "BEFORE UPDATE OF active ON main.categories WHEN NEW.active=0 "
        "AND OLD.id IS NOT shared_category() AND EXISTS ("
        f"SELECT 1 FROM main.items i WHERE i.category_id=OLD.id AND i.device_type<>'{product}') "
        "BEGIN SELECT RAISE(ABORT,'library_product_boundary'); END"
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
    """Recognize the installed role-bound owner."""
    return type(repository) is ConnectedLibraryRepository


class ConnectedLibraryRepository(CatalogRepository):
    peer_delta_generation_window = 128

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.peer_changes = deque(maxlen=self.peer_delta_generation_window)
        self.peer_changes_lock = Lock()

    def _records(self, connection, generation):
        return ConnectedRecords(connection, generation, products=True)

    def _refresh_scopes(self, records):
        if records.shared_categories_changed:
            return ("library", "note_library")
        return ("note_library",) if records.product_scope == "Note" else ("library",)

    @contextmanager
    def note_scope(self):
        scope = _product_scope.set("Note")
        try:
            yield
        finally:
            _product_scope.reset(scope)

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
        return super()._transaction(
            operation, write=write, before_commit=check if write else None, rotation=True
        )

    def _transaction(
        self,
        operation,
        *,
        write=False,
        before_commit=None,
        access=None,
        rotation=False,
        command=None,
    ):
        if type(access) is not AccessContext or (write and not callable(before_commit)):
            raise LibraryError("connected_unauthorized")
        with execution_stage("entry_authority"):
            access.check()
        return self._run_authorized_transaction(
            operation,
            access,
            write=write,
            before_commit=before_commit,
            rotation=rotation,
            command=command,
        )

    def _run_authorized_transaction(
        self,
        operation,
        access,
        *,
        write,
        before_commit,
        rotation=False,
        command=None,
        on_verified=None,
    ):
        """Run immediately after a live policy check or fresh worker capture."""

        product = _product_scope.get()

        def scoped(catalog):
            connection = catalog.connection
            catalog.records.product_scope = product
            # These operations cannot modify Boards. Rotation sources are read
            # explicitly from main with a product and active-state predicate.
            # Other operations keep the scoped views and SQL write guards.
            if command not in {"rotation_move", "rotation_rename", "reconcile_direct"}:
                connection.create_function(
                    "shared_category", 0, lambda: catalog.records.shared_category
                )
                connection.execute(
                    f"CREATE TEMP VIEW items AS SELECT * FROM main.items WHERE device_type='{product}'"
                    " UNION ALL SELECT * FROM main.items"
                    f" WHERE category_id=shared_category() AND device_type<>'{product}'"
                )
                connection.execute(
                    "CREATE TEMP VIEW item_ownership AS SELECT o.* FROM main.item_ownership o "
                    "JOIN temp.items i ON i.id=o.id"
                )
                if write:
                    _protect_product_writes(
                        connection, product, edit_only=command in BOARD_METADATA_EDITS
                    )
            try:
                with ConnectedCommands.edit_read_scope(catalog, command):
                    return operation(catalog)
            except sqlite3.IntegrityError as error:
                if str(error) == "library_product_boundary":
                    raise LibraryError("invalid_operation") from None
                raise

        def commit():
            with execution_stage("commit_authority"):
                access.check()
                before_commit()

        try:
            result = super()._transaction(
                scoped,
                write=write,
                before_commit=commit if write else None,
                rotation=rotation,
            )
        except ApprovalError:
            raise LibraryError("connected_unauthorized") from None
        except LibraryError as error:
            if error.code in VERIFIED_REJECTIONS:
                # SQLite has rolled back. Recheck policy before reporting the conflict.
                access.check()
            raise
        with policy_stage("verification"):
            if on_verified is None:
                access.check()
            else:
                on_verified(result, access.verified_roles())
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
            warning = commands.mutation(command).admit(command, arguments)
            return self._reserve_connected(catalog, access, digest, generation, warning), warning

        return self._run_authorized_transaction(
            operation, access, write=True, before_commit=before_commit, command=command
        )

    @staticmethod
    def _reserve_connected(
        catalog, access, digest, generation, warning, *, nonce=None, payload=None
    ):
        token = library_receipts.reserve(catalog.records, digest, nonce=nonce, payload=payload)
        catalog.connection.execute(
            "INSERT INTO connected_operations VALUES (?,?,?,?,?,?)",
            (
                token.sequence,
                access.actor.digest,
                access.revision,
                generation,
                int(warning),
                catalog.records.product_scope,
            ),
        )
        return token

    @staticmethod
    def _collection(catalog, collection):
        if collection != catalog.metadata.collection_id:
            raise LibraryError("connected_library_changed")

    @staticmethod
    def _generation(catalog, generation):
        if type(generation) is not int or generation != catalog.records.generation:
            raise LibraryError("stale_generation")

    @staticmethod
    def _find_original(catalog, access, *, token=None, nonce=None):
        metadata = catalog.metadata
        if token is not None:
            library_receipts.validate_token(
                token, metadata.collection_id, metadata.operation_sequence
            )
        condition = "r.sequence=?" if token is not None else "r.nonce=?"
        rows = catalog.connection.execute(
            "SELECT r.sequence,r.nonce,r.fingerprint,r.result,o.actor,o.policy_revision,"
            "o.generation,o.warning,o.product FROM receipts r LEFT JOIN connected_operations o "
            "ON o.sequence=r.sequence WHERE " + condition + " LIMIT 2",
            (token.sequence if token is not None else nonce,),
        ).fetchall()
        if not rows and token is None:
            return None
        if len(rows) != 1:
            raise LibraryStorageError("invalid_library_store")
        sequence, original_nonce, digest, payload, *row = rows[0]
        if token is not None and original_nonce != token.nonce:
            raise LibraryError("invalid_operation_token")
        if row[0] != access.actor.digest:
            raise LibraryError("connected_unauthorized")
        if row[4] != catalog.records.product_scope:
            raise LibraryError("operation_mismatch")
        if token is None:
            library_receipts.validate_token(
                library_receipts.OperationToken(metadata.collection_id, sequence, nonce),
                metadata.collection_id,
                metadata.operation_sequence,
            )
        return digest, payload, tuple(row[:4])

    def _original(self, catalog, access, token):
        return self._find_original(catalog, access, token=token)

    def reconcile_direct(self, access, collection, nonce, generation, *, before_commit):
        """Look up one original, fencing a dispatch that has not reached the writer yet."""

        def operation(catalog):
            self._collection(catalog, collection)
            original = self._find_original(catalog, access, nonce=nonce)
            if original is None:
                # An advanced generation cannot disprove a pruned commit. Leave it
                # unresolved. At the same generation, reserve a non-executable
                # tombstone so a late arrival cannot follow an absent reply.
                if generation != catalog.records.generation:
                    raise LibraryError("operation_expired")
                self._reserve_connected(catalog, access, bytes(32), generation, False, nonce=nonce)
                return None
            _, payload, row = original
            if row[2] != generation:
                raise LibraryError("operation_mismatch")
            return library_receipts.decode_result(payload) if payload is not None else None

        return self._transaction(
            operation,
            access=access,
            write=True,
            before_commit=before_commit,
            command="reconcile_direct",
        )

    def execute(
        self,
        authority,
        actor,
        token,
        command,
        arguments,
        generation,
        collection,
        *,
        nonce=None,
        policy_revision=None,
        confirmed=False,
        before_commit,
        include_category_delta=False,
    ):
        if type(authority) is not ConnectedAuthority or not callable(before_commit):
            raise LibraryError("connected_unauthorized")
        # As in Prepare, this capture is the entry check. Retained contexts
        # still go through _transaction and must be checked again on entry.
        with execution_stage("entry_authority"):
            access = authority.capture(actor)
        direct = nonce is not None
        if direct:
            if (
                command not in library_wire.DIRECT_EDITS
                or token is not None
                or type(policy_revision) is not int
                or confirmed is not False
            ):
                raise LibraryError("invalid_operation")
            digest = fingerprint(access.actor, "direct:" + command, arguments)
        else:
            if token is None or policy_revision is not None:
                raise LibraryError("invalid_operation")
            digest = fingerprint(access.actor, command, arguments)
        pending_change = None
        category_delta = None
        saved_delete_delta = include_category_delta and command == "delete_selected"
        omission_reason = None
        if type(confirmed) is not bool:
            raise LibraryError("invalid_operation")

        def operation(catalog):
            try:
                return apply(catalog)
            except LibraryError as error:
                if direct and error.code in VERIFIED_REJECTIONS | {
                    "connected_confirmation_required",
                    "connected_policy_changed",
                    "unavailable_rotation_source",
                    "protected_name",
                    "connected_unauthorized",
                }:
                    raise DirectRejection(error.code) from None
                raise

        def apply(catalog):
            nonlocal pending_change, category_delta, omission_reason, token
            self._collection(catalog, collection)
            original = (
                self._find_original(catalog, access, nonce=nonce)
                if direct
                else self._original(catalog, access, token)
            )
            if original is not None:
                stored_digest, payload, row = original
                if (
                    stored_digest != digest
                    or row[2] != generation
                    or (direct and row[1] != policy_revision)
                ):
                    raise LibraryError("operation_mismatch")
                if payload is not None:
                    if saved_delete_delta:
                        omission_reason = "stored_receipt"
                    return library_receipts.decode_result(payload)
                if direct:
                    raise LibraryError("operation_mismatch")
            if (policy_revision if direct else row[1]) != access.revision:
                raise LibraryError("connected_policy_changed")
            self._generation(catalog, generation)
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            mutation = commands.mutation(command)
            with execution_stage("authorization"):
                warning = mutation.admit(command, arguments)
            if (not direct and warning != bool(row[3])) or (warning and not confirmed):
                raise LibraryError("connected_confirmation_required")
            from .connected_library_delta import (
                capture_board_delete_rotations,
                delete_changes_only_target,
            )

            single_board = False
            delete_rotations = None
            removals = None
            restores = None
            saved_delete_rotations = ()
            if include_category_delta and command == "rotation_purge_selected":
                removals = arguments["targets"]
            elif include_category_delta and command == "purge_selected":
                from .connected_library_delta import capture_board_purges

                with execution_stage("delta_capture"):
                    removals = capture_board_purges(catalog, arguments["identities"])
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
            elif include_category_delta and command in {
                "restore",
                "rename",
                "move",
                "edit",
                "purge",
                "set_tags",
            }:
                single_board = (
                    delete_changes_only_target(catalog, arguments["identity"])
                    if command == "purge"
                    else catalog.linked(arguments["identity"], metadata_only=True) is None
                )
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
                single_board
                if include_category_delta
                else catalog.linked(arguments["identity"], metadata_only=True) is None
            )
            with execution_stage("mutation"):
                result = mutation.execute(command, arguments)
            # Both category trees span products. Invalidate once, only on commit,
            # including when closing authority verification loses the reply.
            catalog.records.shared_categories_changed = command in {
                "add_category",
                "rename_category",
                "delete_category",
                "reorder_categories",
                "move_to_new_category",
                "move_graphic_to_new_category",
                "rotation_add_category",
                "rotation_update_category",
                "rotation_delete_category",
            }
            references = []
            from .domain.library_mutations import BoardMutationRecord
            from .domain.saved_rotation import RotationMetadata, SavedRotation

            for value in result if type(result) is tuple else (result,):
                if isinstance(
                    value,
                    (
                        LibraryItem,
                        BoardMutationRecord,
                        LibraryCategory,
                        RotationMetadata,
                        SavedRotation,
                    ),
                ):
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
            with execution_stage("receipt_persist"):
                if direct:
                    token = self._reserve_connected(
                        catalog, access, digest, generation, False, nonce=nonce, payload=payload
                    )
                else:
                    catalog.connection.execute(
                        "UPDATE receipts SET result=? WHERE sequence=?", (payload, token.sequence)
                    )
            if outcome.generation == generation + 1:
                from .connected_library_delta import retain_peer_change

                with execution_stage("peer_change"):
                    pending_change = retain_peer_change(
                        catalog, token, command, arguments, outcome, isolated=peer_isolated
                    )
            if include_category_delta and outcome.generation == generation + 1:
                from .connected_library_delta import (
                    project_board_row,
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
                        "move",
                        "edit",
                        "set_tags",
                    }
                ):
                    category_delta = project_board_row(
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
                    "rotation_rename",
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
                        command in {"rotation_save", "rotation_move", "rotation_rename"}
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
                        commands.rotation_category_counts,
                    )
            return outcome

        def decorate_reply(_outcome, roles):
            if category_delta is not None and command in {
                "delete",
                "restore",
                "restore_selected",
                "rename",
                "move",
                "edit",
                "set_tags",
            }:
                from .connected_customization import decorate

                decorate(category_delta, roles)

        outcome = self._run_authorized_transaction(
            operation,
            access,
            write=True,
            before_commit=before_commit,
            command=command,
            on_verified=decorate_reply if include_category_delta else None,
        )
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

    def require_collection(
        self, access, expected, *, error=LibraryError, mismatch="connected_library_changed"
    ):
        """Verify a retained binding on its worker without projecting the actor's policy."""
        try:
            collection = self.query(access, {"op": "binding"})["collection"]
        except LibraryError as changed:
            if changed.code != "connected_library_changed":
                raise
            raise error(mismatch) from None
        if collection != expected:
            raise error(mismatch)
        return collection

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

    def _board_details(
        self, catalog, access, identities, generation, encode=None, *, metadata_only=False
    ):
        from .connected_board_deletions import read_many as read_deleters
        from .connected_board_savers import read_many as read_savers

        with catalog.records.board_detail_read_scope():
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            # Finish every member's admission before reading any frame or attribution.
            if metadata_only:
                projected = {}
                for identity in identities:
                    resource, metadata = commands.view_board_metadata(identity)
                    metadata["revision"] = str(metadata["revision"])
                    metadata["can_move"] = access.decision("Recategorize", resource) == "Allowed"
                    if resource.kind == "LibraryItem":
                        metadata["ownership"] = self._metadata(catalog, identity)
                        metadata["catalog_asset_id"] = resource.catalog_asset
                    projected[identity] = metadata
                if encode is not None:
                    return encode(generation, identities, projected.__getitem__)
                return dict(generation=generation, entries=list(projected.values()))
            resources = {identity: commands.view_board(identity) for identity in identities}
            saved = [
                identity
                for identity, resource in resources.items()
                if resource.kind == "LibraryItem"
            ]
            deleted = [identity for identity in saved if resources[identity].deleted]
            savers = read_savers(catalog.connection, saved)
            deleters = read_deleters(catalog.connection, deleted)

            def read_entry(identity):
                return self._board_detail(
                    catalog,
                    access,
                    identity,
                    resources[identity],
                    (savers.get(identity), deleters.get(identity)),
                )

            if encode is not None:
                return encode(generation, identities, read_entry)
            return dict(
                generation=generation, entries=[read_entry(identity) for identity in identities]
            )

    def _board_detail(self, catalog, access, identity, resource, attribution=None):
        if identity in catalog._ranks:
            return library_catalog_wire.original(
                (catalog.catalog.asset(identity), catalog.get(identity)),
                product=catalog.records.product_scope,
            )
        from .connected_board_deletions import read as read_deleter
        from .connected_board_savers import read
        from .domain.connected_access import evaluate

        if resource is None:
            resource = catalog.records.resource(catalog, identity)
        # Group linking must retain scalar saver/deleter display semantics.
        resource = replace(resource, owner=access.owner(resource.owner))
        allowed = evaluate(access.principal, "View", resource) == "Allowed"
        if not allowed:
            raise LibraryError("connected_unauthorized")
        item = catalog.records.item(identity)
        if attribution is None:
            saver = read(catalog.connection, identity)
            deleter = read_deleter(catalog.connection, identity) if item.trashed else None
        else:
            saver, deleter = attribution
        return library_wire.item(item) | {
            "_last_saver": saver,
            "_deleter": deleter,
            "ownership": self._metadata(catalog, identity),
            "is_original": False,
            "catalog_asset_id": resource.catalog_asset,
            "tags": list(item.tags.display) if resource.catalog_asset is None else [],
        }

    @staticmethod
    def _metadata(catalog, identity):
        owner, creator, private, lineage = catalog.records.ownership(identity)
        return Ownership(owner, creator, bool(private), lineage).as_data()

    def _query(self, catalog, access, request):
        op = request["op"]
        if op == "binding":
            return dict(collection=catalog.metadata.collection_id)
        if op in {"categories", "items"}:
            return self._query_board_page(catalog, access, request)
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
            from .connected_library_projection import active_board_category_counts
            from .library_metadata_pages import collection_head

            if request["policy_revision"] != access.revision:
                raise LibraryError("connected_unauthorized")
            collection, _ = collection_head(
                catalog, request["collection"], error="connected_unauthorized"
            )
            counts = active_board_category_counts(catalog, access)
            return dict(
                collection=collection,
                policy_revision=str(access.revision),
                generation=generation,
                **counts,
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
            return self._board_details(
                catalog,
                access,
                request["identities"],
                generation,
                request.get("_encode_board_page"),
                metadata_only=request.get("metadata_only", False),
            )
        if op == "get":
            identity = request["identity"]
            # Every request must pass View before checking a revision or reading its frame.
            commands = ConnectedCommands(catalog, access, new_id=self.new_id, now=self.now)
            resource, metadata = commands.view_board_metadata(identity)
            expected_revision = request.get("expected_revision")
            if expected_revision is not None and metadata["revision"] != expected_revision:
                raise LibraryError("stale_revision")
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
                (catalog.catalog.asset(identity), catalog.get(identity)),
                request["color"],
                product=catalog.records.product_scope,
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
            rows = catalog.records.find_active_board_names(
                request.get("product", "Flagship"),
                key,
                access.owners(access.principal.group),
                limit=2 if request.get("include_detail") else 65,
            )
            if request.get("include_detail"):
                if len(rows) > 1:
                    raise LibraryError("duplicate_name")
                identities = [row[0] for row in rows]
                entries = self._board_details(catalog, access, identities, generation)["entries"]
                return dict(generation=generation, entry=entries[0] if entries else None)
            return dict(
                generation=generation, ids=[row[0] for row in rows[:64]], more=len(rows) > 64
            )
        raise LibraryError("invalid_operation")

    def _query_board_page(self, catalog, access, request):
        from .connected_library_product_reads import read_board_page

        result = read_board_page(catalog, access, request)
        if count := request.get("preview_count"):
            from .domain.connected_access import COLOR_FIELD

            identities = [
                entry["id"]
                for entry in result["entries"]
                if not request.get("rotation_sources") or entry["id"] != COLOR_FIELD
            ][:count]
            result["previews"] = (
                self._board_details(catalog, access, identities, result["generation"])["entries"]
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
