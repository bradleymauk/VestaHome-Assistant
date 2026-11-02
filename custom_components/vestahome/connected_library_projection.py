"""Transaction-local presentation filters; full snapshots remain separately supported."""


def item_visibility(access):
    """Match the role kernel's Library View rule before paging and counting."""
    principal = access.principal
    if principal.controller:
        return "EXISTS (SELECT 1 FROM item_ownership o WHERE o.id=items.id AND o.private=0)", ()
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
