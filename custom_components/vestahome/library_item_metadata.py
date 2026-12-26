"""Transaction-local joined metadata projections; no logical board payload reads."""

from .domain.connected_ownership import Ownership
from .domain.hashtags import HashtagSet, can_edit, can_view
from .domain.library import LibraryError
from .library_database import LibraryStorageError
from .library_records import category_metadata_fields, item_metadata_fields
from .library_tag_records import BOARD_TAG_PROJECTION

COLUMNS = (
    "i.id,i.name,i.category_id,i.captured_utc,i.rank,i.revision,i.trashed,"
    f"i.deleted_utc,i.device_type,i.deleted_category_name,i.name_key,{BOARD_TAG_PROJECTION},"
    "o.owner_group,o.creator_computer,o.private,o.lineage,"
    "c.id,c.name,c.revision,c.position,c.active,c.name_key"
)


def record_tables(all_products):
    # The transaction's temporary ownership view follows its product-scoped items view.
    return ("main.items", "main.item_ownership") if all_products else ("items", "item_ownership")


def joins(all_products):
    items, ownership = record_tables(all_products)
    return (
        f" FROM {items} i JOIN {ownership} o ON o.id=i.id "
        "LEFT JOIN categories c ON c.id=i.category_id "
    )


def project(access, row, *, product):
    try:
        item = item_metadata_fields(row[:11], products=True)
        if product is not None and item["device_type"] != product:
            raise ValueError()
        category_metadata_fields(row[16:22])
        if type(row[14]) is not int or row[14] not in (0, 1):
            raise ValueError()
        original = Ownership(row[12], row[13], bool(row[14]), row[15])
        ownership = Ownership(
            access.owner(original.owner_group),
            original.creator_computer,
            original.private,
            original.lineage,
        )
        tags = HashtagSet.from_json(row[11])
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None
    if not can_view(access.principal, ownership, deleted=item["trashed"]):
        raise LibraryError("connected_unauthorized")
    return dict(
        id=item["id"],
        name=item["name"],
        category=item["category_id"],
        revision=str(item["revision"]),
        tags=list(tags.display),
        deleted=item["trashed"],
        can_edit=can_edit(access.principal, ownership, deleted=item["trashed"]),
        kind="board",
    ) | ({"product": item["device_type"]} if product is None else {})


def read(catalog, access, identity, *, all_products=False):
    if identity in catalog._ranks or catalog.linked(identity, metadata_only=True) is not None:
        raise LibraryError("protected_catalog_tags")
    row = catalog.connection.execute(
        "SELECT " + COLUMNS + joins(all_products) + "WHERE i.id=?", (identity,)
    ).fetchone()
    if row is None:
        # Retain missing/gone and malformed-ownership failures from the existing owner.
        catalog.records.item(identity)
        raise LibraryStorageError("invalid_library_store")
    return project(access, row, product=None if all_products else catalog.records.product_scope)
