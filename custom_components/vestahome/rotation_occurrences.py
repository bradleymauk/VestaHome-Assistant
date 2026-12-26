"""Authorized, detached occurrence presentation in the rotation read transaction."""

from .connected_board_savers import read_many
from .domain.library import LibraryError
from .domain.rotation_sources import is_blank_source


def project(catalog, access, definition, cache):
    catalog.records.resolve_owner = access.owner
    sources = {}
    for entry in definition.entries:
        identity = str(entry.board_id)
        if is_blank_source(identity) or identity in cache or identity in sources:
            continue
        try:
            resource, _revision = catalog.records.board_admission(catalog, identity)
            if access.decision("View", resource) != "Allowed":
                cache[identity] = None
                continue
            value = (
                catalog.catalog.asset(identity)
                if identity in catalog._ranks
                else catalog.records.item(identity)
            )
            sources[identity] = (resource, value.message, value.name)
        except LibraryError as error:
            if error.code not in {"item_missing", "item_gone", "connected_unauthorized"}:
                raise
            cache[identity] = None
    savers = read_many(catalog.connection, tuple(sources)) if sources else {}
    cache.update(
        {identity: (*source, savers.get(identity)) for identity, source in sources.items()}
    )
    rows = []
    for entry in definition.entries:
        identity = str(entry.board_id)
        source = cache.get(identity)
        matched = source is not None and source[1] == entry.message
        row = dict(
            id=str(entry.id),
            board=identity,
            private=source[0].private if matched else False,
            synced=not is_blank_source(identity),
            _last_saver=source[3] if matched else None,
        )
        if matched and not source[0].deleted:
            row["source_name"] = source[2]
        rows.append(row)
    return rows
