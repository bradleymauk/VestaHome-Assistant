"""History projections and visibility on the retained authority/SQL worker."""

import json

from .domain.history import NOTE_HISTORY_TARGET, HistoryError
from .domain.history_identity import history_key
from .domain.library import LibraryError
from .history_wire import project
from .rotation_mixed_history import history_product, retained_rows
from .target_roster import capture_roster


class HistoryScope:
    """Bind History maintenance to its reader, independent of Rotation execution."""

    def __init__(self, connected, access):
        self.connected = connected
        self.access = access

    def transaction(self, operation, *, write=False, before_commit=None):
        return self.connected.repository._transaction(
            lambda catalog: operation(catalog.records),
            access=self.access,
            write=write,
            before_commit=(before_commit or self.access.check) if write else None,
            rotation=True,
        )


def _read_captured_history(host, captured, point, resolve_actor):
    request, service = captured.request, host.library.service
    if request["collection"] != service._startup_collection:
        raise LibraryError("connected_policy_changed")
    query = (
        dict(
            op="get",
            store_id=request["store_id"],
            revision=str(request["revision"]),
            identity=request["identity"],
        )
        if point
        else {"op": "list"}
    )
    return project(
        service._history_owner(),
        query,
        service.attribution_store,
        resolve_actor,
        include_saver=request.get("include_saver", False),
    )


def _history_hidden(connection, identity):
    return (
        connection.execute(
            "SELECT 1 FROM rotation_history_hidden WHERE id=?",
            (history_key("board", identity),),
        ).fetchone()
        is not None
    )


def _stale_point(captured, product):
    captured.access.check()
    request = captured.request
    return dict(
        collection=request["collection"],
        store_id=request["store_id"],
        revision=str(request["revision"]),
        product=product,
        status="stale",
    )


def capture_targets(library, product, register_check):
    """Resolve native identifiers on the loop and fence the map through delivery."""
    participant = library.board_provisioning
    bindings = participant.host.current_bindings() if participant is not None else None
    settings = library.shared_settings
    roster = capture_roster(library, bindings)
    owner = getattr(library, "note_playground", None)

    def check():
        if (
            library.board_provisioning is not participant
            or participant is not None
            and participant.host.current_bindings() != bindings
            or library.shared_settings is not settings
            or not roster.current(library)
            or product == "Note"
            and getattr(library, "note_playground", None) is not owner
        ):
            raise LibraryError("publication_target_unavailable")

    register_check(check)
    return roster.historical(product, owner)


def _connected_row(source, portable):
    """Pair exact captures and mixed summaries without disclosing native target IDs."""
    row = source.copy()
    if "identity" in row:
        row["id"] = row.pop("identity")
    row.pop("_product", None)
    row.pop("product", None)
    native = row.pop("target_id")
    kind = row.setdefault("kind", "board")
    row["target"] = native if kind == "rotation" else portable.get(native)
    row["rotation_revision"] = row.pop("revision", None)
    row.setdefault("author", None)
    row.setdefault("author_accent", None)
    return row


def read(host, captured, fence, portable):
    """Reuse capture owners and typed visibility; never publish or expose native IDs."""
    access, request = captured.access, captured.request
    product = request.get("product", "Flagship")
    point = request["op"] == "history_get"
    collection = request["collection"]
    service = host.library.service

    def admission():
        access.check()
        if service.backup_paused:
            raise LibraryError("history_unavailable")
        if service._startup_collection != collection:
            raise LibraryError("connected_library_changed")

    def check_collection():
        admission()
        if host.repository.query(access, {"op": "policy"})["collection"] != collection:
            raise LibraryError("connected_library_changed")

    check_collection()
    history = HistoryScope(host, access)
    if request["op"] in {"rotation_history_mixed", "rotation_history_hide"}:
        from .rotation_mixed_history import request as mixed_history

        response = mixed_history(history, access, request, admission, fence)
        check_collection()
        return _encode(response)
    if request["op"] == "rotation_history_get":
        from .rotation_history import read as read_rotation

        resolve_actor = host.history_authors(access.verified_roles())
        response = history.transaction(
            lambda records: read_rotation(records, access, request, resolve_actor)
        )
        check_collection()
        return _encode(response)
    try:
        resolve_actor = host.history_authors(access.verified_roles())
        result = _read_captured_history(host, captured, point, resolve_actor)
    except HistoryError as error:
        if point and error.code == "stale_history":
            check_collection()
            return _encode(_stale_point(captured, product))
        raise LibraryError("history_unavailable") from None
    if result["schema_version"] != 5:
        raise LibraryError("history_unavailable")
    sources = (
        [result["record"]]
        if point
        else retained_rows(history, result, fence, admission, resolve_actor)
    )
    rows = [
        _connected_row(row, portable)
        for row in sources
        if history_product(row) == product
        and (row["target_id"] != NOTE_HISTORY_TARGET or NOTE_HISTORY_TARGET in portable)
    ]
    if point:
        if not rows:
            raise LibraryError("history_unavailable")
        if history.transaction(
            lambda records: (
                records.rotation_schema is not None
                and _history_hidden(records.connection, request["identity"])
            )
        ):
            check_collection()
            return _encode(_stale_point(captured, product))
    check_collection()
    # The wire schema describes a mixed page. Capture metadata uses the same
    # public revision on a point read and never exposes the SQLite version.
    return _encode(
        dict(
            collection=collection,
            store_id=result["store_id"],
            revision=result["revision"],
            product=product,
            schema_version=5,
            capture_schema_version=4,
            **({"record": rows[0]} if point else {"entries": rows}),
        )
    )


def _encode(result):
    return json.dumps(dict(version=2, result=result), ensure_ascii=False, separators=(",", ":"))
