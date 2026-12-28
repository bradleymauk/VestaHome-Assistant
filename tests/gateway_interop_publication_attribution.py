"""Exact durable attribution evidence for disposable paired publication tests."""

from custom_components.vestahome.domain.history import NOTE_HISTORY_TARGET
from custom_components.vestahome.owned_merge_history import authors


def saved_publications(history, attribution, publisher, saver):
    state, rows = history.list_metadata()
    recorded = authors(history.repository)
    stamps = {
        (action, subject): actor
        for scope, action, subject, actor in attribution.snapshot() or ()
        if scope == state.store_id
    }
    matches = []
    saver_actor, saved_at = saver
    for row in rows:
        subject = row.identity
        saved_key = ("history_saver", f"{subject}:{saved_at}")
        if stamps.get(saved_key) != saver_actor:
            continue
        # Virtual Note owns its publisher in the capture. A second publish
        # stamp would conceal a regression in provenance or orphan cleanup.
        embedded = row.target_id == NOTE_HISTORY_TARGET
        if (subject in recorded) != embedded or (("publish", subject) in stamps) == embedded:
            raise AssertionError("Expected one durable publisher at its owning boundary.")
        if recorded.get(subject, stamps.get(("publish", subject))) != publisher:
            raise AssertionError("The durable publisher does not match the original actor.")
        matches.append((subject, row.source, row.published_utc))
    return {
        "captures": sorted(matches),
        "history_count": len(rows),
        "revision": state.revision,
        "stamps": sorted((action, subject, actor) for (action, subject), actor in stamps.items()),
    }
