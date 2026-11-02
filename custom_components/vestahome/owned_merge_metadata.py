"""Current local category/catalog metadata; no implicit overwrite or role bypass."""

from .domain.catalog_mutations import CatalogMutations
from .domain.library import LibraryError
from .domain.library_names import comparison_key


def category(catalog, repository, access, name):
    row = catalog.connection.execute(
        "SELECT id FROM categories WHERE active=1 AND name_key=?", (comparison_key(name).encode(),)
    ).fetchone()
    if row is not None:
        return row[0]
    if access.principal.role != "Admin":
        raise LibraryError("merge_category_unavailable")
    return (
        CatalogMutations(catalog, new_id=repository.new_id, now=repository.now)
        .add_category(name)
        .id
    )


def create(catalog, repository, access, request):
    entry = request["entry"]
    if request["kind"] == "category":
        return category(catalog, repository, access, entry["name"]), entry["name"], None
    asset = next(
        (row for row in catalog.catalog.assets if row.identity == request["identity"]), None
    )
    if asset is None or asset.preset_key == "FullColorSolid":
        raise LibraryError("merge_catalog_unavailable")
    if access.principal.role != "Admin":
        raise LibraryError("merge_catalog_permission")
    state = catalog.get(asset.identity)
    # A local overlay cannot overwrite a shared edit or resurrect a shared deletion.
    if state.revision != 1 or state.hidden or state.replacement_id is not None:
        raise LibraryError("merge_catalog_changed")
    if entry["deleted"] and not entry["purged"] and entry["deleted_utc"] is None:
        raise LibraryError("merge_deletion_time_unavailable")
    target = category(catalog, repository, access, entry["category"])
    catalog.update(state, hidden=entry["deleted"], purged=entry["purged"], category_id=target)
    if entry["deleted_utc"] is not None and entry["deleted"]:
        catalog.connection.execute(
            "UPDATE catalog_deletions SET deleted_utc=? WHERE id=?",
            (entry["deleted_utc"], asset.identity),
        )
    return asset.identity, asset.name, None
