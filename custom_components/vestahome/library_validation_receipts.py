"""Bounded reference checks inside the caller's coherent startup transaction."""

from json import loads

from .library_database import LibraryStorageError

REFERENCE_BATCH = 64


def validate_references(connection, references, version, check):
    if not 0 < len(references) <= REFERENCE_BATCH:
        raise LibraryStorageError("invalid_library_store")
    identities = tuple(identity for identity, _revision in references)
    tables = ("categories", "items", "markers", "rotations", "rotation_categories")
    if version in (5, 6, 7, 9, 10):
        tables += ("catalog_overlays",)
    marks = ",".join("?" for _ in identities)
    candidates = " UNION ALL ".join(
        f"SELECT id,revision,{priority} AS priority FROM {table} WHERE id IN ({marks})"
        for priority, table in enumerate(tables)
    )
    # One SQLite result row per bounded reference batch avoids reacquiring the
    # interpreter lock for every candidate row during concurrent HA startup.
    encoded = connection.execute(
        "SELECT json_group_array(json_array(id,revision)) FROM "
        f"(SELECT id,revision FROM ({candidates}) ORDER BY priority)",
        identities * len(tables),
    ).fetchone()[0]
    admitted = {}
    for identity, revision in loads(encoded):
        check()
        # Preserve the prior UNION ALL / fetchone table precedence.
        admitted.setdefault(identity, revision)
    for identity, revision in references:
        check()
        if identity not in admitted or admitted[identity] < revision:
            raise LibraryStorageError("invalid_library_store")
