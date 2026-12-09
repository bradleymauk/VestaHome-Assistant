"""Bounded reference checks inside the caller's coherent startup transaction."""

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
    cursor = connection.execute(
        " UNION ALL ".join(
            f"SELECT id,revision FROM {table} WHERE id IN ({marks})" for table in tables
        ),
        identities * len(tables),
    )
    admitted = {}
    try:
        for identity, revision in cursor:
            check()
            # Preserve the prior UNION ALL / fetchone table precedence. This
            # batch is discarded before another snapshot/admission can use it.
            admitted.setdefault(identity, revision)
        for identity, revision in references:
            check()
            if identity not in admitted or admitted[identity] < revision:
                raise LibraryStorageError("invalid_library_store")
    finally:
        cursor.close()
