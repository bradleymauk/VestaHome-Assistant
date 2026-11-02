"""Retained computer policy owner and trusted standing administrator consent."""

import asyncio
import time
from functools import partial
from uuid import uuid4

from .computer_policy import ComputerPolicyStore, allows
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .gateway_trusted_review import PairingReviewOwner

KEY = "vestahome_computers"


def policy_call(method, *args):
    from .domain.library import LibraryError

    try:
        return method(*args)
    except Exception:
        raise LibraryError("computer_change_unconfirmed") from None


class Computers:
    def __init__(self, hass, library):
        self.hass, self.library = hass, library
        connected = getattr(library, "connected_library", None)
        self.role_bound = getattr(library, "connected_required", False) or connected is not None
        if self.role_bound:
            from .connected_role_store import ConnectedRoleStore

            self.store = (
                connected.authority.store
                if connected is not None
                else ConnectedRoleStore(
                    library.service._repository.database._path.with_name("roles.json")
                )
            )
        else:
            self.store = ComputerPolicyStore(hass.config.path("vestahome", "computers.json"))
        self.snapshot = None
        self.work = None
        self.backup_snapshot = None
        self.tokens = frozenset()

    @property
    def snapshot(self):
        return self.store.snapshot if self.role_bound else self._snapshot

    @snapshot.setter
    def snapshot(self, value):
        self._snapshot = value

    async def load(self):
        def read():
            if self.role_bound and not self.store.path.is_file():
                raise ApprovalError()
            return self.store.read()

        self.snapshot = await self.library.service._call(partial(policy_call, read))

    def manager(self):
        return self.hass.data.get("vestahome_gateway_management")

    def allows(self, token, user, capability=None):
        return token in self.tokens and allows(self.snapshot, token, user, capability)

    async def unpaired(self, token):
        self.tokens = self.tokens - {token}
        value = self.snapshot
        if value is None:
            raise ApprovalError()

        def update(document):
            for row in document["computers"].values():
                if row["token"] == token:
                    row["approved"] = False

        await self.change(value["revision"], update)

    async def retry_setup(self):
        from .gateway_runtime import RUNTIME_KEY, async_setup_gateway

        runtime = self.hass.data.get(RUNTIME_KEY)
        configuration = runtime.configuration if runtime is not None else None
        domain = {}
        if configuration is not None and not configuration.managed:
            domain = dict(
                gateway=dict(
                    enabled=True,
                    origin=configuration.origin,
                    checkpoint_directory=str(configuration.checkpoint_directory),
                )
            )
        return await async_setup_gateway(self.hass, domain)

    def retire(self):
        manager = self.manager()
        if manager is not None:
            manager.sessions.retire()

    async def change(self, revision, mutate, check=None):
        if self.work is not None and not self.work.done():
            raise ApprovalError()
        self.retire()
        self.snapshot = None

        def current():
            if self.hass.data.get(KEY) is not self or self.hass.is_stopping is not False:
                raise ApprovalError()
            if check is not None:
                check()

        fence = CommitFence(current)

        async def retained():
            try:
                self.snapshot = await self.library.service._call(
                    partial(policy_call, self.store.change, revision, mutate, fence.claim)
                )
                return self.snapshot
            finally:
                fence.retire()

        self.work = asyncio.create_task(retained(), name="vestahome-computer-policy")
        # Retrieve even if the caller disconnects; an uncertain save stays blocked
        # until status reload rather than retaining an old permission snapshot.
        self.work.add_done_callback(lambda task: task.exception() if not task.cancelled() else None)
        return await asyncio.shield(self.work)

    def status(self):
        value = self.snapshot
        if value is None:
            raise ApprovalError()
        manager = self.manager()
        return dict(
            revision=str(value["revision"]),
            auto_approve=value["auto_approve"],
            restore_pending=value["restore_pending"],
            ready=manager is not None and not manager.closed,
            computers=[
                dict(
                    client=client,
                    approved=row["approved"],
                    publishing=row["publishing"],
                    scheduling=row["scheduling"],
                    shared_library=True,
                )
                for client, row in sorted(value["computers"].items())
            ],
        )

    async def approved(self, client, principal, *, check=None):
        value = self.snapshot
        if value is None or value["restore_pending"]:
            raise ApprovalError()

        def update(document):
            previous = document["computers"].get(client)
            if self.role_bound:
                if previous is not None and (previous["user"], previous["token"]) != (
                    principal.user_id,
                    principal.token_id,
                ):
                    raise ApprovalError()
                if any(
                    key != client and row["token"] == principal.token_id
                    for key, row in document["computers"].items()
                ):
                    raise ApprovalError()
                if previous is None:
                    group = str(uuid4())
                    document["groups"][group] = "User"
                    document["computers"][client] = dict(
                        user=principal.user_id, token=principal.token_id, group=group, approved=True
                    )
                else:
                    previous["approved"] = True
                return
            for row in document["computers"].values():
                if row["token"] == principal.token_id:
                    row["approved"] = False
            document["computers"][client] = dict(
                user=principal.user_id,
                token=principal.token_id,
                approved=True,
                publishing=previous["publishing"] if previous else True,
                scheduling=previous["scheduling"] if previous else True,
            )

        await self.change(value["revision"], update, check)
        self.tokens = self.tokens | {principal.token_id}

    async def auto_approve(self, manager, identity):
        value = self.snapshot
        pending = manager._request(identity)
        request = pending.submission.request
        if (
            value is None
            or not value["auto_approve"]
            or value["restore_pending"]
            or request.operation != "pair"
            or "content" not in request.scopes
            or request.client in value["computers"]
            or any(
                row["token"] == pending.client.principal.token_id
                for row in value["computers"].values()
            )
        ):
            return
        consent = value.get("auto_approval", value)
        user = await self.hass.auth.async_get_user(
            consent["user"] if self.role_bound else consent["approver_user"]
        )
        reviewer = StandingConsent(self, manager, value, user)
        reviewer.check_owner(manager.owner)
        ledger = await manager.host.snapshot(pending.client.principal)
        reviewer.check_owner(manager.owner)
        if manager._request(identity) is not pending:
            raise ApprovalError()
        reviews = PairingReviewOwner(manager.host.coordinator, manager.owner, manager.host.expected)
        try:
            captured = reviews.capture(
                pending.client.principal,
                pending.submission,
                scopes=frozenset(request.scopes),
                boards=frozenset(request.boards),
                ledger=ledger,
            )
            pending.state = "committing"
            await manager.host.commit(
                reviews, pending.client.principal, captured, pending.submission, reviewer=reviewer
            )
            reviewer.check_owner(manager.owner)
            await self.approved(
                request.client,
                pending.client.principal,
                check=lambda: reviewer.check_owner(manager.owner, check_snapshot=False),
            )
            manager._discard()
        except BaseException:
            pending.state, pending.confirmation = "uncertain", None
            raise
        finally:
            reviews.close()


class StandingConsent:
    """A persisted opt-in is checked against the live granting admin, not the client."""

    def __init__(self, computers, manager, snapshot, user):
        self.computers, self.manager, self.snapshot, self.user = computers, manager, snapshot, user

    def check_owner(self, owner, *, check_snapshot=True):
        consent = self.snapshot.get("auto_approval", self.snapshot)
        token_id = consent["token"] if self.computers.role_bound else consent["approver_token"]
        user_id = consent["user"] if self.computers.role_bound else consent["approver_user"]
        token = self.computers.hass.auth.async_get_refresh_token(token_id)
        if (
            owner is not self.manager.owner
            or (check_snapshot and self.computers.snapshot is not self.snapshot)
            or self.manager.closed
            or self.computers.manager() is not self.manager
            or not self.snapshot["auto_approve"]
            or self.snapshot["restore_pending"]
            or self.user is None
            or not self.user.is_admin
            or not self.user.is_active
            or self.user.id != user_id
            or token is None
            or token.token_type != "normal"
            or token.user is not self.user
        ):
            raise ApprovalError()

    def commit_deadline(self):
        self.check_owner(self.manager.owner)
        return time.monotonic() + 30

    def watch_commit(self, fence):
        self.check_owner(self.manager.owner)
        return self.computers.hass.auth.async_register_revoke_token_callback(
            self.snapshot.get("auto_approval", {}).get(
                "token", self.snapshot.get("approver_token")
            ),
            fence.retire,
        )


def execution_guard(hass, connection, capability):
    """Browser admins operate normally; dedicated computer tokens require approval."""
    token_id, user = getattr(connection, "refresh_token_id", None), connection.user
    token = hass.auth.async_get_refresh_token(token_id)
    if token is not None and token.token_type == "normal":
        return lambda: None
    computers = hass.data.get(KEY)
    snapshot = computers.snapshot if computers is not None else None

    def check():
        from .domain.library import LibraryError

        if (
            computers is None
            or computers.snapshot is not snapshot
            or connection.user is not user
            or connection.refresh_token_id != token_id
            or hass.auth.async_get_refresh_token(token_id) is not token
            or token is None
            or user is None
            or not getattr(user, "is_active", False)
            or not computers.allows(token_id, user.id, capability)
        ):
            raise LibraryError("unauthorized")

        manager = computers.manager()
        session = manager.sessions._sessions.get(token_id) if manager is not None else None
        if session is None:
            raise LibraryError("unauthorized")
        manager.sessions.admit(session[0], session[2], "content").check()

    check()
    return check
