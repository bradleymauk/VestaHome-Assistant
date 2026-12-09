"""Read-only computer History projection on the retained authority/SQL worker."""

import json

from .domain.history import NOTE_HISTORY_TARGET, HistoryError
from .domain.history_identity import history_key
from .domain.library import LibraryError
from .library_service import _history_request


def _read_captured_history(host, captured, point):
    request, service = captured.request, host.library.service
    captured.access.check()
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
    return json.loads(
        _history_request(
            service._history_owner(),
            json.dumps(query),
            service.attribution_store,
            host.history_author,
            include_saver=request.get("include_saver", False),
        )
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


def _is_note(row):
    return row.get("target_id") == NOTE_HISTORY_TARGET or row.get("product") == "Note"


def _native_targets(host):
    participant = host.library.board_provisioning
    bindings = participant.host.current_bindings() if participant is not None else None
    return {native: board for board, native in bindings.native.items()} if bindings else {}


def _project_note(result, rows, portable, collection, *, point, allow_virtual):
    if result["schema_version"] != 5:
        raise LibraryError("history_unavailable")
    if not allow_virtual:
        rows = [row for row in rows if row.get("target_id") != NOTE_HISTORY_TARGET]
    if point and not rows:
        raise LibraryError("history_unavailable")
    rows = [
        dict(row, target_id=portable.get(row["target_id"]))
        if row.get("product") == "Note" and "target_id" in row
        else row
        for row in rows
    ]
    return dict(
        collection=collection,
        store_id=result["store_id"],
        revision=result["revision"],
        product="Note",
        **({"record": rows[0]} if point else {"entries": rows}),
    )


def read(host, captured, fence, virtual=None, *, allow_virtual_note=True):
    """Reuse capture owners and typed visibility; never publish or expose native IDs."""
    access, request = captured.access, captured.request
    note = request.get("product") == "Note"
    product = "Note" if note else "Flagship"
    point = request["op"] == "history_get"
    collection = request["collection"]
    service = host.library.service

    def admission():
        access.check()
        if service._startup_collection != collection:
            raise LibraryError("connected_library_changed")

    def check_collection():
        admission()
        if host.repository.query(access, {"op": "policy"})["collection"] != collection:
            raise LibraryError("connected_library_changed")

    check_collection()
    try:
        result = _read_captured_history(host, captured, point)
    except HistoryError as error:
        if point and error.code == "stale_history":
            check_collection()
            return _encode(_stale_point(captured, product))
        raise LibraryError("history_unavailable") from None
    if note and result["schema_version"] != 5:
        raise LibraryError("history_unavailable")
    rotations = host.library.connected_rotations
    if point:
        if _is_note(result["record"]) != note:
            raise LibraryError("history_unavailable")
        if rotations is not None and rotations.transaction(
            lambda records: _history_hidden(records.connection, request["identity"])
        ):
            check_collection()
            return _encode(_stale_point(captured, product))
    portable = _native_targets(host)
    settings = None if note else host.library.shared_settings
    if settings is not None:
        from .domain.assistant_playground import assistant_playground_identity

        identity = assistant_playground_identity(settings.host.store.context[0])
        if identity in portable and portable[identity] != identity:
            raise LibraryError("publication_target_unavailable")
        portable[identity] = identity
        if virtual is not None:
            if (
                virtual.identity != identity
                or virtual.native in portable
                and portable[virtual.native] != identity
            ):
                raise LibraryError("publication_target_unavailable")
            portable[virtual.native] = identity
    mixed = not point and rotations is not None
    if mixed:
        from .rotation_mixed_history import connected_rows

        rows = connected_rows(rotations, result, product, portable, fence, admission)
    elif point:
        rows = [result["record"]]
    else:
        rows = [row for row in result["entries"] if _is_note(row) == note]
    check_collection()
    if note:
        return _encode(
            _project_note(
                result, rows, portable, collection, point=point, allow_virtual=allow_virtual_note
            )
        )
    capture_schema = 4 if result["schema_version"] == 5 else result["schema_version"]
    if mixed:
        result["capture_schema_version"] = capture_schema
    else:
        for row in rows:
            row["target"] = portable.get(row.pop("target_id"))
            row.setdefault("author", None)
            row.setdefault("author_accent", None)
    if not point:
        result["entries"] = rows
    result["schema_version"] = 5 if mixed else capture_schema
    result["collection"] = collection
    return _encode(result)


def _encode(result):
    return json.dumps(dict(version=2, result=result), ensure_ascii=False, separators=(",", ":"))
