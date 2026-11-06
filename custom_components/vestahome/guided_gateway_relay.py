"""Relay only the existing VestaHome client commands to a same-host HA socket."""

import json

_COMPATIBILITY = "vestahome/connection/check"
_CLIENT = "vestahome/gateway/client"


def _unique(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate gateway field")
        result[name] = value
    return result


def _document(raw):
    if type(raw) is not str:
        raise ValueError("Invalid gateway document")
    value = json.loads(raw, object_pairs_hook=_unique)
    if type(value) is not dict:
        raise ValueError("Invalid gateway document")
    return value


async def relay_guided_gateway(client, upstream):
    """Preserve native HA authentication and retain one command at a time."""
    challenge = await upstream.receive()
    if _document(challenge).get("type") != "auth_required":
        raise ValueError("Missing gateway authentication challenge")
    await client.send(challenge)
    auth = await client.receive()
    if auth is None:
        return
    document = _document(auth)
    if (
        set(document) != {"type", "access_token"}
        or document["type"] != "auth"
        or type(document["access_token"]) is not str
        or not 0 < len(document["access_token"]) <= 4096
    ):
        raise ValueError("Invalid gateway authentication message")
    await upstream.send(auth)
    del auth, document
    result = await upstream.receive()
    state = _document(result).get("type")
    if state not in ("auth_ok", "auth_invalid"):
        raise ValueError("Invalid gateway authentication result")
    await client.send(result)
    if state != "auth_ok":
        return
    expected = _COMPATIBILITY
    previous_id = 0
    while (command := await client.receive()) is not None:
        request = _document(command)
        identifier = request.get("id")
        if (
            request.get("type") != expected
            or type(identifier) is not int
            or identifier <= previous_id
        ):
            raise ValueError("Gateway command is out of scope")
        await upstream.send(command)
        reply = await upstream.receive()
        response = _document(reply)
        if response.get("type") != "result" or response.get("id") != identifier:
            raise ValueError("Gateway response does not match the command")
        await client.send(reply)
        expected = _CLIENT
        previous_id = identifier
