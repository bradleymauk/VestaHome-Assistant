"""Explicit credential receive/original lookup on one approved resumed socket."""

import json
from contextlib import ExitStack

from .domain.board_provisioning import proposal
from .domain.shared_settings import SharedSettingsError, _exact, actor, identity
from .gateway_authorization import GatewayAuthorizationError
from .gateway_commit_fence import CommitFence
from .gateway_pairing_json import _constant, _pairs


def request(payload):
    if type(payload) is not bytes or not 1 <= len(payload) <= 8192:
        return None
    try:
        value = json.loads(
            payload.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant
        )
        _exact(
            value,
            "version kind request coordinator history collection command operation board credential_kind revision value",
        )
        if (
            type(value["version"]) is not int
            or value["version"] != 1
            or value["kind"] != "board-credential-request"
            or value["command"] not in ("receive", "lookup")
        ):
            return None
        for key in ("request", "operation", "collection"):
            identity(value[key])
        for key in ("coordinator", "history"):
            actor(value[key])
        proposal(value["board"], value["credential_kind"], value["revision"], value["value"])
        if value["command"] == "lookup" and value["value"] is not None:
            return None
        return value
    except ValueError, TypeError, UnicodeError, RecursionError, SharedSettingsError:
        return None


class BoardProvisioningGateway:
    def __init__(self, host):
        self.host = host

    async def exchange(self, client, value, check_current, *, policy=None):
        client.check()
        sessions, principal = client.sessions, client.principal
        current = sessions.host.coordinator.capture_read(sessions.owner)
        binding = self.host.current_bindings()
        context = tuple(value[key] for key in ("coordinator", "history", "collection"))
        if context != self.host.store.context or context[:2] != (
            current.identity.coordinator,
            current.identity.history,
        ):
            raise SharedSettingsError("board_provisioning_context_changed")
        native = binding.native.get(value["board"])
        if (
            native is None
            or value["command"] == "receive"
            and value["board"] not in binding.available
        ):
            raise GatewayAuthorizationError()
        leases = [sessions.admit(principal, client._resumed_client, "content")]
        for scope in ("board-profile", "credential"):
            leases.append(sessions.admit(principal, client._resumed_client, scope, native))

        def check():
            client.check()
            check_current()
            current.check()
            for lease in leases:
                lease.check()
            if self.host.current_bindings() is not binding:
                raise SharedSettingsError("board_binding_changed")

        check()
        role_context = None if policy is None else await policy.capture(client, check)
        owner = leases[0].receipt_binding[0]
        if value["command"] == "lookup":
            receipt = await self.host.lookup(value["operation"], owner, check)
        else:
            with ExitStack() as cleanup:

                def recheck():
                    check()
                    fence.limit(principal.commit_deadline())

                fence = CommitFence(recheck, deadline=principal.commit_deadline())
                cleanup.callback(fence.retire)
                cleanup.callback(principal.watch_commit(fence))
                cleanup.callback(current.watch_commit(fence))
                for lease in leases:
                    cleanup.callback(lease.watch_commit(fence))
                worker_fence = fence
                if policy is not None:
                    worker_fence = policy.protect_credential(role_context, fence)
                    cleanup.callback(policy.release, fence)
                receipt = await self.host.receive(
                    value["operation"],
                    owner,
                    value["board"],
                    value["credential_kind"],
                    value["revision"],
                    value["value"],
                    worker_fence,
                    check,
                )
        check()
        if role_context is not None:
            await policy.connected._call(role_context.check)
        if receipt is not None and (receipt["board"], receipt["kind"], receipt["revision"]) != (
            value["board"],
            value["credential_kind"],
            value["revision"],
        ):
            raise SharedSettingsError("credential_operation_mismatch")
        response = {key: item for key, item in value.items() if key not in {"value", "kind"}}
        response.update(kind="board-credential-result", receipt=receipt)
        return json.dumps(response, separators=(",", ":"), ensure_ascii=True).encode("ascii")
