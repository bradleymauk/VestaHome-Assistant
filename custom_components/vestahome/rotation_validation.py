"""Bounded rotation/index admission inside the existing coherent read transaction."""

from .domain.connected_ownership import Ownership
from .domain.library_names import comparison_key
from .domain.saved_rotation import SavedRotationDecoder
from .library_database import LibraryStorageError
from .rotation_records import read_fields

BATCH_SIZE = 64


def validate_rows(records, check):
    connection = records.connection
    cursor = connection.execute(
        "SELECT id,category_id,revision,owner_group,private,created_utc,payload,deleted,"
        "name_key,creator,lineage FROM rotations"
    )
    try:
        while batch := cursor.fetchmany(BATCH_SIZE):
            check()
            decoder = SavedRotationDecoder(product=None)
            identities = tuple(row[0] for row in batch)
            marks = ",".join("?" for _ in identities)
            sources = {identity: set() for identity in identities}
            tags = {identity: set() for identity in identities}
            # Separate bounded scans avoid a source/tag Cartesian product. Foreign
            # keys and complete store integrity are still checked by the caller.
            for identity, entry, source in connection.execute(
                f"SELECT rotation_id,entry_id,source_id FROM rotation_sources WHERE rotation_id IN ({marks})",
                identities,
            ):
                check()
                sources[identity].add((entry, source))
            for identity, key, display in connection.execute(
                f"SELECT rotation_id,tag_key,display FROM rotation_tag_keys WHERE rotation_id IN ({marks})",
                identities,
            ):
                check()
                tags[identity].add((key, display))
            for row in batch:
                check()
                value = read_fields(row[:8], decoder=decoder)
                Ownership(value.owner_group, row[9], value.private, row[10])
                if (
                    row[8] != comparison_key(value.name).encode("utf-8")
                    or sources[value.id]
                    != {(str(entry.id), str(entry.board_id)) for entry in value.definition.entries}
                    or tags[value.id] != {(tag.key, tag.display) for tag in value.tags.tags}
                ):
                    raise LibraryStorageError("invalid_library_store")
    finally:
        cursor.close()
