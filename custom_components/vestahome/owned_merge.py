"""Owned imports: one server-side origin association and receipt per committed item."""

import hashlib
import json
from contextlib import nullcontext

from .domain.connected_access import Resource, evaluate
from .domain.hashtags import HashtagSet
from .domain.library import LibraryError, LibraryItem
from .domain.library_names import comparison_key, mutable_board_identity, saved_board_name
from .domain.owned_merge_names import allocate
from .domain.publication_content import product
from .owned_merge_schema import initialize, present
from .owned_merge_wire import board_frame
from .publication_author import computer_actor, resolve


def _bind(connection, access, source, *, create):
    if access.actor.controller or access.actor.client is None:
        raise LibraryError("connected_unauthorized")
    if not present(connection):
        if not create:
            return False
        initialize(connection)
    row = connection.execute(
        "SELECT owner FROM owned_merge_sources WHERE source=?", (source,)
    ).fetchone()
    if row is None:
        if not create:
            return False
        connection.execute(
            "INSERT INTO owned_merge_sources VALUES(?,?)", (source, access.principal.group)
        )
    elif access.owner(row[0]) != access.principal.group:
        raise LibraryError("connected_unauthorized")
    return True


RESOLVE = frozenset({"merge_resolve", "merge_metadata_resolve"})
CLOSED = "merge_operation_closed"
# Reserved marker for receipts created without an apply payload.
CLOSED_FINGERPRINT = "0" * 64


def operation_belongs_to(operation, client):
    from uuid import UUID

    value = UUID(operation)
    if value.version != 8 or client is None:
        return False
    data = bytearray(value.bytes[:8])
    data[6] = (value.bytes[9] & 0xF0) | (data[6] & 0x0F)
    digest = hashlib.sha256(("vestahome:merge-operation:v1:" + client).encode()).digest()
    return data == digest[:8]


def check_operation(access, request, *, first_resolution=False):
    # Legacy IDs may still apply and their existing receipts remain readable.
    if (first_resolution or request["operation"][14] == "8") and not operation_belongs_to(
        request["operation"], access.actor.client
    ):
        raise LibraryError("connected_unauthorized")


def original(connection, access, request):
    if not _bind(connection, access, request["source"], create=False):
        return None
    if request["op"] in {"merge_original", "merge_metadata_original"} | RESOLVE:
        row = connection.execute(
            "SELECT result,actor,source,kind,identity FROM owned_merge_operations WHERE operation=?",
            (request["operation"],),
        ).fetchone()
        if row is None:
            return None
        if row[1:] != (
            access.actor.digest,
            request["source"],
            request["kind"],
            request["identity"],
        ):
            raise LibraryError("connected_unauthorized")
        return json.loads(row[0])
    return _association(connection, request["source"], request["kind"], request["identity"])


def _catalog_origins(repository, access, request):
    def operation(catalog):
        repository._collection(catalog, request["collection"])
        source = request["source"]
        bound = _bind(catalog.connection, access, source, create=False)
        return {
            "entries": [
                entry
                | {
                    "association": (
                        _association(catalog.connection, source, entry["kind"], entry["identity"])
                        if bound
                        else None
                    )
                }
                for entry in request["entries"]
            ]
        }

    return repository._transaction(operation, access=access)


def _association(connection, source, kind, identity):
    row = connection.execute(
        "SELECT canonical,name FROM owned_merge_origins WHERE source=? AND kind=? AND identity=?",
        (source, kind, identity),
    ).fetchone()
    return None if row is None else dict(canonical=row[0], name=row[1], state="committed")


def closed_receipt(request):
    result = {
        key: request[key] for key in ("collection", "source", "kind", "identity", "operation")
    }
    result.update(canonical=None, name="Closed operation", state="held", reason=CLOSED)
    return result


def resolve_original(connection, access, request):
    _bind(connection, access, request["source"], create=True)
    previous = original(connection, access, request)
    if previous is not None:
        return previous
    check_operation(access, request, first_resolution=True)
    result = closed_receipt(request)
    if request["kind"] == "history":
        result["retained"] = False
    _retain(connection, access, request, CLOSED_FINGERPRINT, result)
    return result


def _retain(connection, access, request, fingerprint, result):
    connection.execute(
        "INSERT INTO owned_merge_operations VALUES(?,?,?,?,?,?,?)",
        (
            request["operation"],
            access.actor.digest,
            request["source"],
            request["kind"],
            request["identity"],
            fingerprint,
            json.dumps(result, separators=(",", ":")),
        ),
    )


def apply(connection, access, request, create):
    check_operation(access, request)
    _bind(connection, access, request["source"], create=True)
    fingerprint = hashlib.sha256(
        json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    previous = connection.execute(
        "SELECT result,actor,fingerprint FROM owned_merge_operations WHERE operation=?",
        (request["operation"],),
    ).fetchone()
    if previous is not None:
        if previous[2] == CLOSED_FINGERPRINT or previous[1:] != (access.actor.digest, fingerprint):
            raise LibraryError("operation_mismatch")
        return json.loads(previous[0])
    existing = original(connection, access, request | {"op": "merge_origin"})
    held = None
    if existing is None:
        connection.execute("SAVEPOINT owned_merge_item")
        try:
            canonical, name, author = create()
        except LibraryError as error:
            if error.code not in {
                "merge_category_unavailable",
                "merge_deletion_time_unavailable",
                "merge_catalog_permission",
                "merge_catalog_changed",
                "merge_catalog_unavailable",
                "merge_rotation_source",
            }:
                raise
            connection.execute("ROLLBACK TO owned_merge_item")
            held = error.code
            canonical, name, author = None, request["entry"]["name"], None
        finally:
            connection.execute("RELEASE owned_merge_item")
        if held is None:
            connection.execute(
                "INSERT INTO owned_merge_origins VALUES(?,?,?,?,?,?)",
                (request["source"], request["kind"], request["identity"], canonical, name, author),
            )
    else:
        canonical, name = existing["canonical"], existing["name"]
    result = {
        key: request[key] for key in ("collection", "source", "kind", "identity", "operation")
    }
    result.update(
        canonical=canonical, name=name, state="held" if held else "committed", reason=held
    )
    _retain(connection, access, request, fingerprint, result)
    return result


def board(repository, access, request, before_commit):
    if request["op"] == "merge_origins":
        return _catalog_origins(repository, access, request)
    write = request["op"] in {"merge_apply", "merge_metadata_apply"} | RESOLVE
    frame = (
        board_frame(request["entry"])
        if request["kind"] == "board" and write and request["op"] not in RESOLVE
        else None
    )

    def operation(catalog):
        repository._collection(catalog, request["collection"])
        if request["op"] in RESOLVE:
            return resolve_original(catalog.connection, access, request)
        if request["op"] not in {"merge_apply", "merge_metadata_apply"}:
            return original(catalog.connection, access, request)
        if (
            evaluate(access.principal, "Create", Resource("LibraryItem", access.principal.group))
            != "Allowed"
        ):
            raise LibraryError("connected_unauthorized")

        def create():
            if request["kind"] in {"board", "history", "catalog"}:
                mutable_board_identity(request["identity"])
                saved_board_name(request["entry"]["name"])
            if request["kind"] in {"rotation", "rotation_category", "rotation_retired"}:
                from .owned_merge_rotations import create as create_rotation

                return create_rotation(catalog, repository, access, request)
            if request["kind"] in {"category", "catalog"}:
                from .owned_merge_metadata import create

                return create(catalog, repository, access, request)
            from .domain.catalog_mutations import CatalogMutations

            entry, records = request["entry"], catalog.records
            if frame is None:
                raise LibraryError("invalid_operation")
            device_type = records.product_scope
            if entry["deleted"] and entry["deleted_utc"] is None:
                raise LibraryError("merge_deletion_time_unavailable")
            records.name_owner = access.principal.group
            records.owner_scope, records.resolve_owner = access.owners, access.owner
            commands = CatalogMutations(catalog, new_id=repository.new_id, now=repository.now)
            key = comparison_key(entry["category"])
            category = (
                records.connection.execute(
                    "SELECT c.id FROM owned_merge_origins o JOIN categories c ON c.id=o.canonical WHERE o.source=? AND o.kind='category' AND o.identity=? AND c.active=1",
                    (request["source"], entry["category_origin"]),
                ).fetchone()
                if entry["category_origin"] is not None
                else None
            )
            if category is None:
                category = records.connection.execute(
                    "SELECT id FROM categories WHERE active=1 AND name_key=?", (key.encode(),)
                ).fetchone()
            if category is None and entry["deleted"]:
                from .domain._library_names import SAVED_CATEGORY_ID

                category = (SAVED_CATEGORY_ID,)
            if category is None:
                if access.principal.role != "Admin":
                    raise LibraryError("merge_category_unavailable")
                category = (commands.add_category(entry["category"]).id,)
            reserved = {comparison_key(asset.name) for asset in catalog.catalog.assets}
            profile = resolve(computer_actor(access.actor.client), access.authority.store.read())
            name = (
                entry["name"]
                if entry["deleted"]
                else allocate(
                    entry["name"],
                    None if profile is None else profile["name"],
                    lambda value: (
                        value in reserved or records.name_exists(value, product=device_type)
                    ),
                    records.namespace_count() + len(reserved),
                )
            )
            item = LibraryItem(
                str(repository.new_id()),
                name,
                category[0],
                frame,
                entry["captured_utc"],
                records.new_rank(),
                trashed=entry["deleted"],
                deleted_utc=entry["deleted_utc"],
                deleted_category_name=entry["category"] if entry["deleted"] else None,
                device_type=device_type,
                tags=HashtagSet(entry.get("tags", [])),
            )
            records.write_item(item)
            records.assign(item, access.principal.group, access.actor.client, False)
            from .connected_board_savers import record

            record(records.connection, item, access.actor)
            return item.id, name, computer_actor(access.actor.client)

        return apply(catalog.connection, access, request, create)

    with (
        repository.note_scope() if frame is not None and product(frame) == "Note" else nullcontext()
    ):
        return repository._transaction(
            operation,
            write=write,
            before_commit=before_commit if write else None,
            access=access,
        )
