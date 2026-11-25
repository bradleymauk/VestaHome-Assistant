"""Bounded full item admission in the caller's coherent startup read transaction."""

from .domain.hashtags import HashtagSet
from .domain.library import LibraryItem
from .library_database import LibraryStorageError
from .library_records import ITEM_COLUMNS, category_metadata_fields


def validate_items(records, check_deadline, rank):
    columns = ",".join("i." + column for column in ITEM_COLUMNS.split(","))
    cursor = records.connection.execute(
        f"SELECT {columns},c.id,c.name,c.revision,c.position,c.active,c.name_key,t.payload "
        "FROM items i LEFT JOIN categories c ON c.id=i.category_id "
        "LEFT JOIN item_tags t ON t.id=i.id"
    )
    try:
        while batch := cursor.fetchmany(64):
            for row in batch:
                check_deadline()
                fields = records._item_fields(row[:12])
                category_metadata_fields(row[12:18])
                tags = HashtagSet() if row[18] is None else HashtagSet.from_json(row[18])
                item = LibraryItem(**fields, tags=tags)
                if item.order > rank:
                    raise LibraryStorageError("invalid_library_store")
    finally:
        cursor.close()
