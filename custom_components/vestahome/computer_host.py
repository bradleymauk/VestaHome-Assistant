"""Retained computer policy owner and trusted standing administrator consent."""

import asyncio
import time
from functools import partial
from uuid import uuid4

from .computer_policy import ComputerPolicyStore, allows
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .gateway_trusted_review import PairingReviewOwner
from .guided_enrollment import GUIDED_TOKEN_PREFIX
from .guided_enrollment import STATE_KEY as ENROLLMENT_KEY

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

    async def load(self, *, startup=False):
        def read():
            if self.role_bound and not self.store.path.is_file():
                raise ApprovalError()
            return self.store.read()

        connected = getattr(self.library, "connected_library", None)
        call = partial(policy_call, read)
        participant = (
            connected if self.role_bound and connected is not None else self.library.service
        )
        run = participant.async_startup_read if startup else participant._call
        self.snapshot = await run(call)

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

    async def change(self, revision, mutate, check=None, *, maintenance=False):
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
                run = (
                    self.library.service._backup_call if maintenance else self.library.service._call
                )
                self.snapshot = await run(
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

    async def approved(
        self, client, principal, *, check=None, label=None, customization=None, app_version=None
    ):
        value = self.snapshot
        if (
            value is None
            or value["restore_pending"]
            or client in value.get("forgotten_computers", {})
        ):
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
                    if customization is not None:
                        from .connected_customization import profile

                        document.setdefault("customizations", {})[group] = profile(customization)
                else:
                    previous["approved"] = True
                if label is not None:
                    document.setdefault("client_labels", {})[client] = label
                if app_version is not None:
                    from .connected_client_version import version

                    document.setdefault("client_versions", {})[client] = version(app_version)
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

    async def standing_consent(self, manager, value):
        consent = value.get("auto_approval", value)
        user = await self.hass.auth.async_get_user(
            consent["user"] if self.role_bound else consent["approver_user"]
        )
        reviewer = StandingConsent(self, manager, value, user)
        reviewer.check_owner(manager.owner)
        return reviewer

    async def approve_guided(self, manager, identity, payload):
        """Consume only consent bound to this credential and initial content request."""
        pending = manager._request(identity)
        request = pending.submission.request
        principal = pending.client.principal
        token = self.hass.auth.async_get_refresh_token(principal.token_id)
        label = getattr(token, "client_name", None)
        if not isinstance(label, str) or not label.startswith(GUIDED_TOKEN_PREFIX):
            return False
        records = self.hass.data.get(ENROLLMENT_KEY)
        enrollment = records and records.pairing_delivery(
            pending.submission.operation_id, request.client, principal.token_id, principal.user_id
        )
        if enrollment is None:
            # A saved guided credential can also submit a repeat pair after unpair.
            # Verify the original binding and leave the request for an administrator.
            try:
                await manager.recover_pair_review(pending.client, payload, pending.submission)
            except ApprovalError:
                if manager.pending is pending:
                    manager._discard()
                raise
            return True
        value = self.snapshot
        if (
            request.operation != "pair"
            or tuple(request.scopes) != ("content",)
            or request.boards
            or value is None
            or request.client in value["computers"]
            or any(row["token"] == principal.token_id for row in value["computers"].values())
        ):
            raise ApprovalError()
        reviewer = GuidedConsent(self, manager, value, records, enrollment)
        await self._commit_initial(manager, identity, pending, reviewer, enrollment.request)
        records.complete_pairing(enrollment)
        await records.flush()
        return True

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
        reviewer = await self.standing_consent(manager, value)
        await self._commit_initial(manager, identity, pending, reviewer)

    async def _commit_initial(self, manager, identity, pending, reviewer, display=None):
        request = pending.submission.request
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
            pending.captured = captured
            if display is not None:
                pending.enrollment = dict(
                    label=display.label,
                    customization=dict(
                        zip(("name", "accent", "preview"), display.profile, strict=True)
                    )
                    if display.profile is not None
                    else None,
                    app_version=display.app_version,
                )
            pending.state = "committing"
            await manager.host.commit(
                reviews,
                pending.client.principal,
                captured,
                pending.submission,
                reviewer=reviewer,
                enrollment=pending.enrollment,
            )
            reviewer.check_owner(manager.owner)
            await self.approved(
                request.client,
                pending.client.principal,
                check=lambda: reviewer.check_owner(manager.owner, check_snapshot=False),
                **pending.enrollment,
            )
            await manager.host.finish_enrollment()
            await manager.activate_settled()
            reviewer.check_owner(manager.owner, check_snapshot=False)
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


class GuidedConsent:
    """Fence commit with the live consent, computer credential and policy snapshot."""

    def __init__(self, computers, manager, snapshot, records, enrollment):
        self.computers, self.manager, self.snapshot = computers, manager, snapshot
        self.records, self.enrollment = records, enrollment

    def check_owner(self, owner, *, check_snapshot=True):
        hass = self.computers.hass
        consent = self.enrollment.consent
        token = hass.auth.async_get_refresh_token(consent.token)
        computer = hass.auth.async_get_refresh_token(self.enrollment.delivered_token)
        if (
            hass.is_stopping
            or owner is not self.manager.owner
            or self.manager.closed
            or self.computers.manager() is not self.manager
            or (check_snapshot and self.computers.snapshot is not self.snapshot)
            or self.snapshot["restore_pending"]
            or self.snapshot["revision"] != consent.policy_revision
            or hass.data.get(ENROLLMENT_KEY) is not self.records
            or not self.records.current(self.enrollment)
            or token is None
            or token.token_type != "normal"
            or token.expire_at is not None
            and token.expire_at <= time.time()
            or token.user.id != consent.user
            or not token.user.is_active
            or not token.user.is_admin
            or computer is None
            or computer.token_type != "long_lived_access_token"
            or computer.user is not token.user
        ):
            raise ApprovalError()
        self.manager._pairing()
        if consent.automatic:
            StandingConsent(self.computers, self.manager, self.snapshot, token.user).check_owner(
                owner, check_snapshot=check_snapshot
            )

    def commit_deadline(self):
        self.check_owner(self.manager.owner)
        return time.monotonic() + 30

    def watch_commit(self, fence):
        self.check_owner(self.manager.owner)
        return self.computers.hass.auth.async_register_revoke_token_callback(
            self.enrollment.consent.token, fence.retire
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
