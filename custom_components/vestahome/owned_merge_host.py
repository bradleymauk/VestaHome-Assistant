"""Loop/worker bridge for automatic owned content imports; never publishes."""

import json
from functools import partial

from .domain.library import LibraryError
from .owned_merge import board


async def request(host, captured, admission, fence):
    access, value = captured.access, captured.request
    admission()
    await host._call(access.check)
    if access.actor.controller:
        raise LibraryError("connected_unauthorized")
    policy = await host._call(partial(host.repository.query, access, {"op": "policy"}))
    if policy["collection"] != value["collection"]:
        raise LibraryError("connected_policy_changed")
    if value["op"] == "merge_capabilities":
        result = dict(version=1, kinds=["category", "board", "catalog", "history", "schedule"])
    elif value["op"] == "merge_schedule_prepare" or value.get("kind") == "schedule":
        from .owned_merge_schedule import request

        result = await request(host, captured, admission, fence)
    elif value.get("kind") == "history":
        from .owned_merge_history import execute

        result = await host._call(partial(execute, host, access, value, fence.claim))
    else:
        result = await host._call(partial(board, host.repository, access, value, fence.claim))
    await host._call(access.check)
    admission()
    return json.dumps(dict(version=2, result=result), separators=(",", ":"))
