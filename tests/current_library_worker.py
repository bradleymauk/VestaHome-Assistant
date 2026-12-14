"""Requests from a synthetic HA controller through the installed Library owner."""

import json

from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage

ACTOR = ServerActor(None, "synthetic-admin", "synthetic-browser", True)


async def request(owner, op, **fields):
    text = await owner.connected_library.request(
        ACTOR, json.dumps(dict(version=2, op=op, **fields)), lambda: None
    )
    return json.loads(text)["result"]


async def prepare(owner, command, arguments):
    policy = await request(owner, "policy")
    fields = dict(
        command=command,
        arguments=arguments,
        collection=policy["collection"],
        generation=policy["generation"],
    )
    prepared = await request(owner, "prepare", **fields)
    return fields | {"token": prepared["token"], "confirmed": prepared["confirmation_required"]}


async def prepare_board(owner, name="Synthetic candle"):
    return await prepare(
        owner,
        "create",
        dict(
            name=name,
            category_id=SAVED_CATEGORY_ID,
            message=LogicalMessage.blank().to_data(),
        ),
    )
