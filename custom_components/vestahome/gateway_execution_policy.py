"""Bounded current execution choices on the exact content-approved client socket."""

import json
from uuid import UUID

from .computer_policy import allows
from .gateway_approvals import ApprovalError
from .gateway_pairing_json import _pairs


def request(payload):
    if type(payload) is not bytes or len(payload) > 512:
        return None
    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=_pairs)
        if (
            type(value) is not dict
            or set(value) != {"version", "kind", "request"}
            or type(value["version"]) is not int
            or value["version"] != 1
            or value["kind"] != "execution-policy-request"
            or type(value["request"]) is not str
            or str(UUID(value["request"])) != value["request"]
            or not UUID(value["request"]).int
        ):
            return None
        return value["request"]
    except ValueError, TypeError, UnicodeError:
        return None


def response(manager, client, identity):
    client.check()
    grant = client.sessions.admit(client.principal, client._resumed_client, "content")
    grant.check()
    computers = manager.computers
    value = computers.snapshot if computers is not None else None
    if not allows(value, client.principal.token_id, client.principal.user_id):
        raise ApprovalError()
    current = manager.host.coordinator.capture_read(manager.owner)
    return json.dumps(
        dict(
            version=1,
            kind="execution-policy-result",
            request=identity,
            client=client._resumed_client,
            coordinator=current.identity.coordinator,
            history=current.identity.history,
            sharedLibrary=True,
            publishing=allows(
                value, client.principal.token_id, client.principal.user_id, "publishing"
            ),
            scheduling=allows(
                value, client.principal.token_id, client.principal.user_id, "scheduling"
            ),
        ),
        separators=(",", ":"),
    ).encode()
