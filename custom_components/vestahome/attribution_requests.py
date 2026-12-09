"""Trusted worker context around validated product operations, without new wire fields."""

from .attribution_store import COMPUTER_ACTOR, attributed
from .author_presentation import present
from .library_wire import parse, token


def request(call, store, actor, payload, *, schedule=False, computer=None, library=None):
    def project():
        encoded = call()
        scope = library.validate_startup().collection_id if library is not None else None
        return present(encoded, store, scope=scope)

    if store is None or actor is None:
        return project()
    if schedule:
        from .schedule_wire import parse as parse_schedule

        value = parse_schedule(payload, native_original=True)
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
        return project()
    with attributed(store, actor, action, subject, creator=creator):
        current = COMPUTER_ACTOR.set(computer)
        try:
            return project()
        finally:
            COMPUTER_ACTOR.reset(current)


def history(call, store, record):
    with attributed(store, record.actor_id, "publish", record.summary.identity, saver=record.saver):
        return call()
