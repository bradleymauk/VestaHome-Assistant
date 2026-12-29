"""Worker-side role capture bound to a server-established session, never JSON."""

import hashlib
import json
from dataclasses import dataclass

from .connected_role_store import ConnectedRoleStore, canonical
from .domain.connected_access import Principal, Resource, evaluate
from .domain.library import LibraryError
from .gateway_authorization import _identity
from .library_database import _off_loop


@dataclass(frozen=True, slots=True, repr=False)
class ServerActor:
    """Only a trusted HA adapter supplies these authenticated security identities."""

    client: str | None
    user: str
    token: str
    controller: bool = False

    def __post_init__(self):
        if type(self.controller) is not bool or (self.client is None) != self.controller:
            raise LibraryError("connected_unauthorized")
        for value in (self.user, self.token, *(() if self.controller else (self.client,))):
            _identity(value)

    @property
    def digest(self):
        return hashlib.sha256(
            json.dumps(
                [self.client, self.user, self.token, self.controller], separators=(",", ":")
            ).encode()
        ).digest()


class ConnectedAuthority:
    """The existing Library worker serializes this store with content operations."""

    def __init__(self, store):
        if type(store) is not ConnectedRoleStore:
            raise LibraryError("connected_unauthorized")
        self.store = store

    def capture(self, actor, *, restore_review=False):
        return self._capture(actor, restore_review=restore_review)[0]

    def _capture(self, actor, *, restore_review):
        _off_loop()
        if type(actor) is not ServerActor:
            raise LibraryError("connected_unauthorized")
        actor.__post_init__()
        try:
            if not self.store.path.is_file():
                raise ValueError()
            value = self.store.read_authority()
            if value["restore_pending"] and not (restore_review and actor.controller):
                raise ValueError()
            if actor.controller:
                principal = Principal(None, controller=True)
            else:
                row = value["computers"].get(actor.client)
                if (
                    row is None
                    or not row["approved"]
                    or (row["user"], row["token"]) != (actor.user, actor.token)
                ):
                    raise ValueError()
                group = canonical(value, row["group"])
                principal = Principal(group, value["groups"][group])
            category_policy = value.get("category_permissions")
            category_grant = (
                category_policy["manage_category"][
                    "ha_controller" if actor.controller else principal.role.lower()
                ]
                == "allow"
                if category_policy is not None
                else None
            )
            access = AccessContext(
                self,
                actor,
                value["revision"],
                principal,
                tuple(sorted(value["aliases"].items())),
                restore_review,
                category_grant,
            )
            return access, value
        except Exception:
            raise LibraryError("connected_unauthorized") from None


@dataclass(frozen=True, slots=True, repr=False)
class AccessContext:
    authority: ConnectedAuthority
    actor: ServerActor
    revision: int
    principal: Principal
    aliases: tuple = ()
    restore_review: bool = False
    category_grant: bool | None = None

    def decision(self, action, resource):
        if (
            self.category_grant is not None
            and action == "ManageCategories"
            and resource == Resource("SharedSettings")
        ):
            return "Allowed" if self.category_grant else "Denied"
        return evaluate(self.principal, action, resource)

    def owner(self, group):
        return dict(self.aliases).get(group, group)

    def require_publication(self, *, scheduled):
        """Check the delivery right separately from source and target eligibility."""
        action = "Schedule" if scheduled else "Publish"
        if self.decision(action, Resource("LibraryItem", self.principal.group)) != "Allowed":
            raise LibraryError("connected_unauthorized")

    def owners(self, group):
        return (group, *(old for old, target in self.aliases if target == group))

    def check(self):
        self.verified_roles()

    def reviewed_roles(self):
        """Use only the captured revision on the loop. The worker rechecks before commit."""
        roles = self.authority.store.snapshot
        if roles is None or roles["revision"] != self.revision:
            raise LibraryError("connected_policy_changed")
        return roles

    def _same_identity(self, fresh):
        return fresh.principal == self.principal and fresh.aliases == self.aliases

    def execution_access(self, authority, *, changed=None):
        """Refresh an execution grant on the worker, never widen an ordinary read.

        Profile edits may advance the revision. The caller still fences the
        execution epoch for revoke/regrant and checks its own action and target.
        """
        if authority is self.authority:
            fresh = authority.capture(self.actor)
            if self._same_identity(fresh):
                return fresh
        raise changed or LibraryError("connected_policy_changed")

    def verified_roles(self):
        """Read fresh authority and allow only the matching reply to use its profile data."""
        fresh, roles = self.authority._capture(self.actor, restore_review=self.restore_review)
        if (
            fresh.revision != self.revision
            or not self._same_identity(fresh)
            or fresh.category_grant != self.category_grant
        ):
            raise LibraryError("connected_policy_changed")
        return roles
