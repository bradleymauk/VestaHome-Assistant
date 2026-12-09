"""Transaction-local presentation filters; full snapshots remain separately supported."""

from .domain.connected_access import Resource


def board_lifecycle_permissions(access, identity, *, deleted, ownership, linked=None, edit=False):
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
    actions = ("Delete", "Restore", "Purge")
    if edit:
        actions += ("Rename", "Recategorize", "SetPrivacy")
    permissions = {
        "can_privacy" if action == "SetPrivacy" else "can_" + action.lower(): access.decision(
            action, resource
        )
        == "Allowed"
        and not (original and action == "Purge")
        for action in actions
    }
    if edit:
        permissions["can_copy"] = (
            not deleted
            and access.decision("View", resource) == "Allowed"
            and access.decision(
                "Create", Resource("LibraryItem", access.principal.group, resource.private)
            )
            == "Allowed"
        )
        permissions["can_set_tags"] = (
            not original
            and not deleted
            and access.decision("Overwrite", resource) in {"Allowed", "ConfirmationRequired"}
        )
    return permissions


def item_visibility(access):
    """Match the role kernel's Library View rule before paging and counting."""
    principal = access.principal
    if principal.controller:
        return "EXISTS (SELECT 1 FROM item_ownership o WHERE o.id=items.id)", ()
    owners = access.owners(principal.group)
    own = "o.owner_group IN (" + ",".join("?" for _ in owners) + ")"
    deleted = "1" if principal.role == "Admin" else "items.trashed=0 OR " + own
    parameters = tuple(owners) + (() if principal.role == "Admin" else tuple(owners))
    return (
        f"EXISTS (SELECT 1 FROM item_ownership o WHERE o.id=items.id AND (o.private=0 OR {own}) AND ({deleted}))",
        parameters,
    )


def deleted_originals_visible(access):
    return access.principal.controller or access.principal.role in {"Owner", "Admin"}
