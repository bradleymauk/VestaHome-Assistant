"""Complete settings exchange on one resumed principal; no implicit activation."""

import json
from contextlib import ExitStack
from dataclasses import dataclass
from types import MappingProxyType

from .domain.shared_board_profiles import profiles
from .domain.shared_settings import SharedSettings, SharedSettingsError, _exact, identity
from .gateway_authorization import GatewayAuthorizationError
from .gateway_authorization import _identity as native_identity
from .gateway_commit_fence import CommitFence
from .gateway_pairing_json import _constant, _pairs

MAX_BYTES = 256 * 1024


@dataclass(frozen=True, slots=True, repr=False)
class BoardBindings:
    """Trusted host assignments, never inferred from names, addresses or client data."""

    native: object
    available: frozenset[str]

    def __post_init__(self):
        if type(self.native) is not dict or len(self.native) > 256:
            raise SharedSettingsError()
        for portable, native in self.native.items():
            identity(portable)
            native_identity(native)
        if (
            type(self.available) is not frozenset
            or not self.available <= self.native.keys()
            or len(set(self.native.values())) != len(self.native)
        ):
            raise SharedSettingsError()
        object.__setattr__(self, "native", MappingProxyType(dict(self.native)))


def request(payload):
    """Strict bounded envelope; snapshot strings retain exact original receipt bytes."""
    if type(payload) is not bytes or not 1 <= len(payload) <= MAX_BYTES:
        return None
    try:
        value = json.loads(
            payload.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant
        )
        _exact(
            value,
            "version kind request coordinator history collection command operation expected proposed",
        )
        if (
            type(value["version"]) is not int
            or value["version"] != 1
            or value["kind"] != "shared-settings-request"
        ):
            return None
        for field in ("request", "collection"):
            identity(value[field])
        for field in ("coordinator", "history"):
            native_identity(value[field])
        command = value["command"]
        if command not in ("read", "update", "lookup"):
            return None
        if command == "read":
            if value["operation"] is not None:
                return None
        else:
            identity(value["operation"])
        for field in ("expected", "proposed"):
            if command == "update":
                if type(value[field]) is not str:
                    return None
                snapshot = SharedSettings(value[field].encode("utf-8"))
                if snapshot.context != tuple(
                    value[key] for key in ("coordinator", "history", "collection")
                ):
                    return None
            elif value[field] is not None:
                return None
        return value
    except (
        ValueError,
        TypeError,
        UnicodeError,
        RecursionError,
        SharedSettingsError,
        GatewayAuthorizationError,
    ):
        return None


class SharedSettingsGateway:
    """Explicitly composed retained participant; receiving data never applies local settings."""

    def __init__(self, host, bindings, zones):
        self.host, self.bindings, self.zones = host, bindings, frozenset(zones)

    async def exchange(self, client, value, check_current, *, policy=None):
        client.check()
        sessions, principal = client.sessions, client.principal
        grant = sessions.admit(principal, client._resumed_client, "content")
        if "board-profile" not in grant.scopes:
            raise GatewayAuthorizationError()
        coordinator = sessions.host.coordinator.capture_read(sessions.owner)
        binding = self.bindings()
        if type(binding) is not BoardBindings:
            raise SharedSettingsError()
        leases = [grant]

        def check():
            client.check()
            check_current()
            coordinator.check()
            for lease in leases:
                lease.check()
            if self.bindings() is not binding or self.host.closed:
                raise SharedSettingsError("shared_settings_context_changed")

        def authorize(snapshot):
            if snapshot is None:
                return
            if (
                snapshot.context != self.host.store.context
                or snapshot.context
                != tuple(value[key] for key in ("coordinator", "history", "collection"))
                or snapshot.context[:2]
                != (coordinator.identity.coordinator, coordinator.identity.history)
            ):
                raise SharedSettingsError("shared_settings_context_changed")
            for board in profiles(snapshot.document()):
                native = binding.native.get(board)
                if native is None:
                    raise SharedSettingsError("unknown_shared_board")
                leases.append(
                    sessions.admit(principal, client._resumed_client, "board-profile", native)
                )
            check()

        check()
        if self.host.store.context != tuple(
            value[key] for key in ("coordinator", "history", "collection")
        ):
            raise SharedSettingsError("shared_settings_context_changed")
        current = await self.host.read(check)
        authorize(current)
        role_context = None if policy is None else await policy.capture(client, check)
        command = value["command"]
        if command == "read":
            result = current
        elif command == "lookup":
            result = await self.host.lookup(value["operation"], grant.receipt_binding[0], check)
            authorize(result)
        else:
            expected = SharedSettings(value["expected"].encode("utf-8"))
            proposed = SharedSettings(value["proposed"].encode("utf-8"))
            authorize(expected)
            authorize(proposed)
            with ExitStack() as cleanup:
                fence = CommitFence(check, deadline=principal.commit_deadline())
                cleanup.callback(fence.retire)
                cleanup.callback(principal.watch_commit(fence))
                cleanup.callback(coordinator.watch_commit(fence))
                for lease in leases:
                    cleanup.callback(lease.watch_commit(fence))
                worker_fence = fence
                if policy is not None:
                    worker_fence = policy.protect(role_context, expected, proposed, fence)
                    cleanup.callback(policy.release, fence)
                result = await self.host.update(
                    value["operation"],
                    grant.receipt_binding[0],
                    expected,
                    proposed,
                    binding.available,
                    self.zones,
                    worker_fence,
                    check,
                )
        # A plain read captures the role after loading Settings. Updates and
        # original lookups await another worker after that capture.
        if policy is not None and command != "read":
            await policy.validate_delivery(role_context, check)
        check()
        response = {
            key: value[key]
            for key in (
                "version",
                "request",
                "coordinator",
                "history",
                "collection",
                "command",
                "operation",
            )
        }
        response.update(
            kind="shared-settings-result",
            snapshot=None if result is None else result.export().decode("utf-8"),
        )
        payload = json.dumps(response, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        if len(payload) > MAX_BYTES:
            raise SharedSettingsError()
        check()
        return payload
