"""Transaction-local access filters for both complete and paged Library reads."""

from .domain.connected_access import Resource, supports_board_privacy, supports_board_tags


def project_board_rows(catalog, access, summaries, entries, scope, permissions):
    """Keep permission inputs typed and disclose only the requested wire fields."""
    compact = scope.note and not permissions
    ownership = (
        {}
        if compact
        else catalog.records.page_ownership(row.id for row in summaries if not row.is_original)
    )
    links = catalog.page_links(ownership) if permissions and ownership else {}
    for row, entry in zip(summaries, entries, strict=True):
        if scope.presentation and row.catalog_rank is not None:
            entry["catalog_rank"] = str(row.catalog_rank)
        if not compact or not scope.users_only:
            entry["is_original"] = row.is_original
        if compact:
            continue
        owner = None if row.is_original else ownership[row.id]
        if not scope.note:
            entry["ownership"] = owner.as_data() if owner else None
        if permissions:
            resource = (
                Resource("CatalogOriginal", deleted=scope.deleted, catalog_asset=row.id)
                if row.is_original
                else catalog.records.saved_resource(owner, scope.deleted, links.get(row.id))
            )
            if scope.note:
                entry["private"] = resource.private
            entry.update(board_lifecycle_permissions(access, resource))


def board_lifecycle_permissions(access, resource):
    original = resource.kind == "CatalogOriginal"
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
        not resource.deleted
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

    return active_category_counts(
        catalog,
        item_visibility(access),
        include_originals=include_originals,
        product=catalog.records.product_scope,
    )


def deleted_originals_visible(access):
    return access.principal.controller or access.principal.role in {"Owner", "Admin"}
