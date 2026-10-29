"""Retained HA-only identity management and metadata-only change waiting."""

import asyncio
import json
from functools import partial

from . import connected_role_management as management
from .connected_role_store import canonical
from .domain.library import LibraryError
from .gateway_approvals import ApprovalError


class ConnectedManagement:
    def __init__(self, host):
        self.host = host
        self.changed = asyncio.Event()

    async def request(self, access, request, admission, fence):
        host, op = self.host, request["op"]
        if op == "policy_watch":
            self.changed.clear()
            current = await host._call(partial(host.authority.capture, access.actor))
            if current.revision == request["revision"]:
                try:
                    await asyncio.wait_for(self.changed.wait(), 1)
                except TimeoutError:
                    pass
            admission()
            fresh = await host._call(partial(host.authority.capture, access.actor))
            result = dict(policy_revision=str(fresh.revision))
        else:
            if not access.actor.controller:
                raise LibraryError("connected_unauthorized")

            def work():
                access.check()
                store = host.authority.store
                if op == "computer_status":
                    value = store.read()
                    return dict(
                        revision=str(value["revision"]),
                        restore_pending=value["restore_pending"],
                        computers=[
                            dict(
                                client=client,
                                approved=row["approved"],
                                group=canonical(value, row["group"]),
                                role=value["groups"][canonical(value, row["group"])],
                            )
                            for client, row in sorted(value["computers"].items())
                        ],
                    )
                if op == "computer_review":
                    return management.review(
                        store.read(),
                        request["kind"],
                        request["source"],
                        request["target"],
                        request.get("role"),
                    )
                if op == "computer_original":
                    original = store.read()["operations"].get(request["operation"])
                    if original is not None and original["actor"] != access.actor.digest.hex():
                        raise LibraryError("connected_unauthorized")
                    return original

                if op == "computer_restore_review":
                    if request["confirmed"] is not True:
                        raise LibraryError("connected_confirmation_required")

                    def release(value):
                        if not value["restore_pending"]:
                            raise LibraryError("connected_policy_changed")
                        value.update(restore_pending=False, auto_approve=False)
                        for row in value["computers"].values():
                            row["approved"] = False

                    value = store.change(request["revision"], release, fence.claim)
                    return dict(
                        policy_revision=str(value["revision"]), fresh_approval_required=True
                    )

                def commit():
                    access.check()
                    fence.claim()

                return management.commit(
                    store,
                    access.actor.digest.hex(),
                    request["operation"],
                    request["review"],
                    request["confirmed"],
                    commit,
                )

            def guarded():
                try:
                    return work()
                except ApprovalError:
                    raise LibraryError("connected_policy_changed") from None

            result = await host._call(guarded)
            admission()
            if op in {"computer_commit", "computer_restore_review"}:
                self.changed.set()
        host._current()
        return json.dumps(dict(version=2, result=result), separators=(",", ":"))
