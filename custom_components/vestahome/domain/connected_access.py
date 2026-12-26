"""Role actions and UI privacy; snapshot delivery is not a secrecy boundary.

Only trusted hosts resolve principals/record ownership. Never deserialize these
facts from an operation request or infer them from author/name presentation.
"""

from dataclasses import dataclass
from uuid import UUID

ROLES = frozenset({"User", "Owner", "Admin"})
KINDS = frozenset(
    {"LibraryItem", "CatalogOriginal", "Schedule", "PublishedMessage", "SharedSettings"}
)
ACTIONS = frozenset(
    {
        "View",
        "Create",
        "Overwrite",
        "Rename",
        "Recategorize",
        "Delete",
        "Restore",
        "Purge",
        "SetPrivacy",
        "Publish",
        "Schedule",
        "CancelSchedule",
        "EditSchedule",
        "CreateCategory",
        "ManageCategories",
        "ManageQuietHours",
        "ViewQuietHours",
        "ApproveQuietHoursOverride",
        "ManageDevices",
        "ManageComputers",
    }
)
COLOR_FIELD = "b34fa6e0-4d76-4fcb-9f82-51dad74b0001"


def group_identity(value: object) -> bool:
    """Group identifiers are canonical nonempty UUIDs, never friendly names."""
    if type(value) is not str:
        return False
    try:
        identity = UUID(value)
        return str(identity) == value and identity.int != 0
    except ValueError:
        return False


@dataclass(frozen=True, slots=True, repr=False)
class Principal:
    """Current host-resolved group and role; this type does not authenticate."""

    group: str | None
    role: str = "User"
    available: bool = True
    controller: bool = False


@dataclass(frozen=True, slots=True, repr=False)
class Resource:
    """Record metadata from storage, excluding names and message payloads."""

    kind: str
    owner: str | None = None
    private: bool = False
    deleted: bool = False
    catalog_asset: str | None = None


def _valid(principal, resource):
    return (
        type(principal) is Principal
        and type(resource) is Resource
        and type(principal.available) is bool
        and principal.available
        and type(principal.controller) is bool
        and type(principal.role) is str
        and principal.role in ROLES
        and (principal.group is None if principal.controller else group_identity(principal.group))
        and type(resource.kind) is str
        and resource.kind in KINDS
        and type(resource.private) is bool
        and type(resource.deleted) is bool
        and (resource.owner is None or group_identity(resource.owner))
        and (resource.catalog_asset is None or group_identity(resource.catalog_asset))
        and (not resource.private or resource.owner is not None)
        and (
            resource.kind != "CatalogOriginal"
            or (
                resource.catalog_asset is not None
                and resource.owner is None
                and not resource.private
            )
        )
    )


def _allow(condition):
    return "Allowed" if condition else "Denied"


def supports_board_privacy(resource, private):
    return not (private and resource.catalog_asset is not None)


def supports_board_tags(resource):
    return resource.kind == "LibraryItem" and resource.catalog_asset is None


def evaluate(principal, action, resource):
    """Authoritative action rule / client presentation decision; unknown facts deny."""
    if not _valid(principal, resource) or type(action) is not str or action not in ACTIONS:
        return "Denied"
    if action == "CreateCategory":
        return _allow(
            resource.kind == "SharedSettings"
            and not resource.private
            and not resource.deleted
            and resource.owner is None
            and resource.catalog_asset is None
        )
    admin = principal.controller or principal.role == "Admin"
    if action.startswith("Manage") or action in {"ViewQuietHours", "ApproveQuietHoursOverride"}:
        allowed = (
            resource.kind == "SharedSettings"
            and not resource.private
            and not resource.deleted
            and resource.owner is None
            and (
                action == "ViewQuietHours"
                or principal.controller
                or (admin and action != "ManageComputers")
            )
        )
        if allowed and action == "ApproveQuietHoursOverride":
            return "ConfirmationRequired"
        return _allow(allowed)
    own = (
        resource.owner is None and not resource.private
        if principal.controller
        else resource.owner == principal.group
    )
    manage_private = principal.controller and resource.private and resource.kind == "LibraryItem"
    if action == "View":
        return "Allowed" if manage_private else _presentation(principal, resource, own, admin)
    if resource.catalog_asset == COLOR_FIELD and action not in {"Publish", "Schedule"}:
        return "Denied"
    if resource.kind == "Schedule" and action == "CancelSchedule":
        return _allow(not resource.deleted and (own or admin))
    if manage_private and action in {
        "Rename",
        "Recategorize",
        "Delete",
        "Overwrite",
        "Restore",
        "Purge",
    }:
        return _library(principal, action, resource, own, admin)
    if resource.private and (not own or principal.controller):
        return "Denied"
    if action == "Create":
        return _allow(own and not resource.deleted and resource.kind in {"LibraryItem", "Schedule"})
    if resource.kind == "Schedule":
        return _allow(not resource.deleted and own and action in {"EditSchedule", "SetPrivacy"})
    if resource.kind == "CatalogOriginal":
        return _catalog(principal, action, resource)
    if resource.kind != "LibraryItem":
        return "Denied"
    return _library(principal, action, resource, own, admin)


def _presentation(principal, resource, own, admin):
    if resource.kind == "PublishedMessage":
        return _allow(not resource.private and not resource.deleted)
    if resource.kind == "SharedSettings":
        return "Denied"
    if resource.private and not own:
        return "Redacted" if resource.kind == "Schedule" and not resource.deleted else "Denied"
    if resource.kind == "CatalogOriginal" and resource.deleted:
        return _allow(admin or principal.role == "Owner")
    return _allow(not resource.deleted or own or admin)


def _catalog(principal, action, resource):
    if action in {"Publish", "Schedule"}:
        return _allow(not resource.deleted)
    privileged = principal.controller or principal.role in {"Owner", "Admin"}
    if action in {"Delete", "Overwrite"} and not resource.deleted and privileged:
        return "ConfirmationRequired"
    if action == "Recategorize" and not resource.deleted:
        return _allow(principal.controller or principal.role == "Admin")
    return _allow(action == "Restore" and resource.deleted and privileged)


def _library(principal, action, resource, own, admin):
    if action in {"Restore", "Purge"}:
        return _allow(resource.deleted and (own or admin))
    if action == "SetPrivacy":
        return _allow(own and not principal.controller)
    if resource.deleted:
        return "Denied"
    if action in {"Publish", "Schedule"}:
        return "Allowed"
    if action in {"Rename", "Recategorize", "Delete"}:
        return _allow(own or admin)
    if action == "Overwrite":
        if own:
            return "Allowed"
        if admin or principal.role == "Owner":
            return "ConfirmationRequired"
    return "Denied"
