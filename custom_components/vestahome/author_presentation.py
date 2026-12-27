"""Read-only display projection of retained authors; never infer attribution."""

import json

from .publication_author import ASSISTANT_NAME, PREFIX


def present(
    encoded, store, *, scope=None, resolve_actor=None, imported_actors=None, include_saver=False
):
    """Decorate product UI reads on the same worker without changing stored data."""
    if (store is None and not imported_actors) or type(encoded) is not str:
        return encoded
    document = json.loads(encoded)
    if type(document) is not dict:
        return encoded
    result = present_document(
        document,
        store,
        scope=scope,
        resolve_actor=resolve_actor,
        imported_actors=imported_actors,
        include_saver=include_saver,
    )
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def present_document(
    document, store, *, scope=None, resolve_actor=None, imported_actors=None, include_saver=False
):
    """Enrich a detached projection before the transport encodes it."""
    scope = document.get("collection_id", document.get("store_id", scope))
    if not scope or (store is None and not imported_actors):
        return document
    rows = (store.snapshot() or ()) if store is not None else ()
    entries = document.get("entries", [])
    for key in ("record", "entry"):
        if type(document.get(key)) is dict:
            entries = [*entries, document[key]]
    if type(document.get("id")) is str:
        entries = [*entries, document]
    for entry in entries:
        identity = entry.get("id")
        if include_saver and resolve_actor is not None and type(identity) is str:
            prefix = identity + ":"
            matches = [
                (subject[len(prefix) :], actor)
                for row_scope, action, subject, actor in rows
                if row_scope == scope and action == "history_saver" and subject.startswith(prefix)
            ]
            if len(matches) == 1:
                saved, saver = matches[0]
                display = resolve_actor(saver)
                entry["last_saver"] = dict(
                    name=display["name"] if display else None,
                    accent=display["accent"] if display else None,
                    saved_utc=saved,
                )
        actors = {
            actor
            for row_scope, action, subject, actor in rows
            if row_scope == scope
            and (
                action in ("publish", "schedule_creator")
                and subject == identity
                or action == "create"
                and subject.startswith("record:" + str(identity) + ":")
            )
        }
        actor = (
            imported_actors[identity]
            if imported_actors is not None and identity in imported_actors
            else next(iter(actors))
            if len(actors) == 1
            else None
        )
        profile = resolve_actor(actor) if actor is not None and resolve_actor is not None else None
        entry["author"] = (
            profile["name"]
            if profile is not None
            else (
                ASSISTANT_NAME
                if actor is not None and resolve_actor is None and not actor.startswith(PREFIX)
                else None
            )
        )
        if resolve_actor is not None:
            entry["author_accent"] = profile["accent"] if profile is not None else None
    return document
