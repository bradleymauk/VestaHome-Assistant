"""Trusted worker context around validated product operations, without new wire fields."""

from .attribution_store import attributed
from .library_wire import parse, token


def request(call, store, actor, payload, *, schedule=False):
    if store is None or actor is None:
        return call()
    if schedule:
        from .schedule_wire import parse as parse_schedule

        value = parse_schedule(payload)
    else:
        value = parse(payload)
    op = value.get("op") if type(value) is dict else None
    if schedule and op in ("create", "edit", "delete", "quiet"):
        action, subject = (
            "schedule_" + op,
            (value["id"] + ":" if "id" in value else "") + value["request_id"],
        )
        creator = value.get("id") if op == "create" else None
    elif not schedule and op == "execute":
        action, subject, creator = value.get("command"), token(value.get("token")).nonce, None
    else:
        return call()
    with attributed(store, actor, action, subject, creator=creator):
        return call()


def history(call, store, record):
    with attributed(store, record.actor_id, "publish", record.summary.identity):
        return call()
