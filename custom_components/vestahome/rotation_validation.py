"""Bounded rotation/index admission inside the existing coherent read transaction."""

from .domain.connected_ownership import Ownership
from .domain.hashtags import MAXIMUM_TAGS
from .domain.library_names import comparison_key
from .domain.saved_rotation import SavedRotationDecoder
from .library_database import LibraryStorageError
from .library_tag_records import checked_tags
from .rotation_records import SAVED_ROW_COLUMNS, decode_saved_row

BATCH_SIZE = 64


def validate_rows(records, check):
    connection = records.connection
    cursor = connection.execute(
        f"SELECT {SAVED_ROW_COLUMNS},name_key,creator,lineage FROM rotations"
    )
    try:
        while batch := cursor.fetchmany(BATCH_SIZE):
            check()
            decoders = {
                product: SavedRotationDecoder(product=product) for product in ("Flagship", "Note")
            }
            identities = tuple(row[0] for row in batch)
            marks = ",".join("?" for _ in identities)
            sources = {identity: set() for identity in identities}
            tags = {identity: [] for identity in identities}
            # Separate bounded scans avoid a source/tag Cartesian product. Foreign
            # keys and complete store integrity are still checked by the caller.
            for identity, entry, source in connection.execute(
                f"SELECT rotation_id,entry_id,source_id FROM rotation_sources WHERE rotation_id IN ({marks})",
                identities,
            ):
                check()
                sources[identity].add((entry, source))
            for identity, key, display, slot in connection.execute(
                f"SELECT rotation_id,tag_key,display,slot FROM rotation_tag_keys WHERE rotation_id IN ({marks})",
                identities,
            ):
                check()
                if len(tags[identity]) >= MAXIMUM_TAGS:
                    raise LibraryStorageError("invalid_library_store")
                tags[identity].append((key, display, slot))
            for row in batch:
                check()
                decoder = decoders.get(row[8])
                if decoder is None:
                    raise LibraryStorageError("invalid_library_store")
                value = decode_saved_row(row[:9], checked_tags(tags[row[0]]), decoder=decoder)
                Ownership(value.owner_group, row[10], value.private, row[11])
                if row[9] != comparison_key(value.name).encode("utf-8") or sources[value.id] != {
                    (str(entry.id), str(entry.board_id)) for entry in value.definition.entries
                }:
                    raise LibraryStorageError("invalid_library_store")
    finally:
        cursor.close()
