"""Trusted worker context around validated product operations, without new wire fields."""

from .attribution_store import COMPUTER_ACTOR, attributed
from .author_presentation import present


def schedule(call, store, actor, payload, *, computer=None):
    if store is None or actor is None:
        return present(call(), store)
    from .schedule_wire import parse

    value = parse(payload, native_original=True)
    op = value.get("op") if type(value) is dict else None
    if op not in ("create", "edit", "delete", "quiet"):
        return present(call(), store)
    action = "schedule_" + op
    subject = (value["id"] + ":" if "id" in value else "") + value["request_id"]
    creator = value["id"] if op == "create" else None
    with attributed(store, actor, action, subject, creator=creator):
        current = COMPUTER_ACTOR.set(computer)
        try:
            return present(call(), store)
        finally:
            COMPUTER_ACTOR.reset(current)


def history(call, store, record):
    with attributed(store, record.actor_id, "publish", record.summary.identity, saver=record.saver):
        return call()
