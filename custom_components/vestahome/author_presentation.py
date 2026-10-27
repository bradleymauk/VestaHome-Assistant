"""Read-only display projection of retained authors; never infer attribution."""

import json

from .user_profiles import ASSISTANT_NAME


def present(encoded, store, *, scope=None):
    """Decorate product UI reads on the same worker without changing stored data."""
    if store is None or type(encoded) is not str:
        return encoded
    document = json.loads(encoded)
    if type(document) is not dict:
        return encoded
    scope = document.get("collection_id", document.get("store_id", scope))
    if not scope:
        return encoded
    rows = store.snapshot() or ()
    entries = document.get("entries", [])
    for key in ("record", "entry"):
        if type(document.get(key)) is dict:
            entries = [*entries, document[key]]
    if type(document.get("id")) is str:
        entries = [*entries, document]
    for entry in entries:
        identity = entry.get("id")
        known = any(
            row_scope == scope
            and (
                action in ("publish", "schedule_creator")
                and subject == identity
                or action == "create"
                and subject.startswith("record:" + str(identity) + ":")
            )
            for row_scope, action, subject, _actor in rows
        )
        entry["author"] = ASSISTANT_NAME if known else None
    return json.dumps(document, ensure_ascii=False, separators=(",", ":"))
