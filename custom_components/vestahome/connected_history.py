"""Read-only computer History projection on the retained authority/SQL worker."""

import json

from .domain.history import HistoryError
from .domain.history_identity import history_key
from .domain.library import LibraryError
from .library_service import _history_request


def read(host, captured, admission, virtual=None):
    """Reuse capture owners and typed visibility; never publish or expose native IDs."""
    access, request = captured.access, captured.request
    admission()
    access.check()
    if request["collection"] != host.library.service._startup_collection:
        raise LibraryError("connected_policy_changed")
    payload = {"op": "list"}
    if request["op"] == "history_get":
        payload = dict(
            op="get",
            store_id=request["store_id"],
            revision=str(request["revision"]),
            identity=request["identity"],
        )
    service = host.library.service
    try:
        result = json.loads(
            _history_request(
                service._history_owner(),
                json.dumps(payload),
                service.attribution_store,
                host.history_author,
                include_saver=request.get("include_saver", False),
            )
        )
    except HistoryError:
        raise LibraryError("history_unavailable") from None
    participant = host.library.board_provisioning
    bindings = participant.host.current_bindings() if participant is not None else None
    portable = {native: board for board, native in bindings.native.items()} if bindings else {}
    settings = host.library.shared_settings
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
    rotations = host.library.connected_rotations
    if request["op"] == "history_list" and rotations is not None:
        from .rotation_mixed_history import connected_page

        result = connected_page(rotations, result, portable)
        rows = []
    else:
        rows = result.get("entries", [result.get("record")])
        if (
            rotations is not None
            and request["op"] == "history_get"
            and rotations.transaction(
                lambda records: (
                    records.connection.execute(
                        "SELECT 1 FROM rotation_history_hidden WHERE id=?",
                        (history_key("board", request["identity"]),),
                    ).fetchone()
                    is not None
                )
            )
        ):
            raise LibraryError("stale_history")
    for row in rows:
        row["target"] = portable.get(row.pop("target_id"))
        row.setdefault("author", None)
        row.setdefault("author_accent", None)
    result["collection"] = request["collection"]
    access.check()
    admission()
    return json.dumps(dict(version=2, result=result), ensure_ascii=False, separators=(",", ":"))
