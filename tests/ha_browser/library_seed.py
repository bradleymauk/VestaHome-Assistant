"""Fresh browser test content through the normal role-bound host, not legacy writes."""

import json

from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.library_host import DATA_KEY
from custom_components.vestahome.library_receipts import OperationResult


async def connected_change(hass, command, *args, **kwargs):
    owner = hass.data[DATA_KEY]
    user, token = hass.data["vestahome_browser_seed_principal"]
    actor = ServerActor(None, user.id, token.id, user.is_admin)

    def current():
        assert hass.data[DATA_KEY] is owner and not hass.is_stopping
        assert user.is_active and user.refresh_tokens[token.id] is token

    async def request(op, **values):
        return json.loads(
            await owner.connected_library.request(
                actor, json.dumps({"version": 2, "op": op, **values}), current
            )
        )["result"]

    columns = {
        "add_category": ("name",),
        "create": ("name", "category_id", "message"),
        "delete": ("identity", "revision"),
        "move": ("identity", "revision", "category_id"),
        "rename": ("identity", "revision", "name"),
    }[command]
    assert len(args) <= len(columns)
    arguments = dict(zip(columns, args, strict=False)) | kwargs
    assert set(arguments) == set(columns)
    for key, value in arguments.items():
        if type(value) is LogicalMessage:
            arguments[key] = json.loads(value.to_json())
        elif key == "revision":
            arguments[key] = str(value)
    policy = await request("policy")
    descriptor = {
        "collection": policy["collection"],
        "generation": policy["generation"],
        "command": command,
        "arguments": arguments,
    }
    prepared = await request("prepare", **descriptor)
    result = await request("execute", token=prepared["token"], confirmed=False, **descriptor)
    return OperationResult(
        int(result["generation"]),
        tuple((identity, int(revision)) for identity, revision in result["references"]),
        result["affected"],
    )
