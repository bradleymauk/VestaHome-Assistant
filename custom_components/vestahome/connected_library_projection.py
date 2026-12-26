"""Transaction-local access filters for both complete and paged Library reads."""

from .domain.connected_access import Resource, supports_board_privacy, supports_board_tags


def project_board_page_permissions(
    catalog, access, entries, *, deleted, note=False, permissions=True
):
    ownership = catalog.records.page_ownership(
        entry["id"] for entry in entries if not entry.get("is_original", False)
    )
    links = catalog.page_links(ownership) if permissions and ownership else {}
    for entry in entries:
        identity = entry["id"]
        if note:
            original = entry.get("is_original", False)
            metadata = None if original else ownership[identity].as_data()
            entry.update(is_original=original, private=metadata["private"] if metadata else False)
        else:
            metadata = None if entry["is_original"] else ownership[identity].as_data()
            entry["ownership"] = metadata
        if permissions:
            entry.update(
                board_lifecycle_permissions(
                    access,
                    identity,
                    deleted=deleted,
                    ownership=metadata,
                    linked=links.get(identity),
                )
            )


def board_lifecycle_permissions(access, identity, *, deleted, ownership, linked=None):
    original = ownership is None
    resource = (
        Resource("CatalogOriginal", deleted=deleted, catalog_asset=identity)
        if original
        else Resource(
            "LibraryItem",
            access.owner(ownership["owner_group"]),
            ownership["private"],
            deleted,
            linked,
        )
    )
    actions = ("Delete", "Restore", "Purge", "Rename", "Recategorize", "SetPrivacy")
    permissions = {
        "can_privacy" if action == "SetPrivacy" else "can_" + action.lower(): access.decision(
            action, resource
        )
        == "Allowed"
        and not (original and action == "Purge")
        for action in actions
    }
    permissions["can_copy"] = (
        not deleted
        and access.decision("View", resource) == "Allowed"
        and access.decision(
            "Create", Resource("LibraryItem", access.principal.group, resource.private)
        )
        == "Allowed"
    )
    permissions["can_privacy"] &= supports_board_privacy(resource, not resource.private)
    permissions["can_set_tags"] = supports_board_tags(resource) and access.decision(
        "Overwrite", resource
    ) in {"Allowed", "ConfirmationRequired"}
    return permissions


def item_visibility(access):
    """Match the role kernel's Library View rule before paging and counting."""
    condition, parameters = joined_item_visibility(access, items="items")
    return (
        f"EXISTS (SELECT 1 FROM item_ownership o WHERE o.id=items.id AND ({condition}))",
        parameters,
    )


def joined_item_visibility(access, *, items):
    """Apply the Board visibility rule when ownership is already joined as o."""
    return _owned_content_visibility(access, ownership="o", deleted=f"{items}.trashed")


def rotation_visibility(access):
    """Apply the same View rule to Rotation rows read as r."""
    return _owned_content_visibility(access, ownership="r", deleted="r.deleted")


def _owned_content_visibility(access, *, ownership, deleted):
    # SQL expressions come from the fixed query aliases above, not the request.
    principal = access.principal
    if principal.controller:
        return "1", ()
    owners = tuple(access.owners(principal.group))
    own = f"{ownership}.owner_group IN (" + ",".join("?" for _ in owners) + ")"
    visible = f"({ownership}.private=0 OR {own})"
    if principal.role == "Admin":
        return visible, owners
    return f"{visible} AND ({deleted}=0 OR {own})", owners + owners


def active_board_category_counts(catalog, access, *, include_originals=True):
    from .library_catalog_pages import active_category_counts

    product_supports_originals = (
        catalog.records.product_scope == "Flagship" or catalog.note_color_field
    )
    return active_category_counts(
        catalog,
        item_visibility(access),
        include_originals=include_originals and product_supports_originals,
        product=catalog.records.product_scope,
    )


def deleted_originals_visible(access):
    return access.principal.controller or access.principal.role in {"Owner", "Admin"}
