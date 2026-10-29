"""Role authority participant in a sealed content bundle, never credentials."""

import json
import sqlite3
from contextlib import closing

from .connected_role_store import ConnectedRoleStore
from .gateway_approvals import ApprovalError

FILENAME = "roles.json"
MARKER = "roles.registered"
MAX_BYTES = 262144


def presence(directory, regular):
    files = (FILENAME, MARKER)
    present = [
        name for name in files if (directory / name).exists() or (directory / name).is_symlink()
    ]
    if present and len(present) != 2:
        raise ApprovalError()
    for name in present:
        regular(directory / name)
        if (directory / name).stat().st_size > MAX_BYTES:
            raise ApprovalError()
    return tuple(present)


def snapshot(directory):
    store = ConnectedRoleStore(directory / FILENAME)
    if not store.path.is_file():
        raise ApprovalError()
    value = store.read()
    with closing(
        sqlite3.connect((directory / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as reader:
        reader.execute("PRAGMA trusted_schema=OFF")
        for owner, creator in reader.execute(
            "SELECT DISTINCT owner_group,creator_computer FROM item_ownership WHERE owner_group IS NOT NULL"
        ):
            if owner not in value["groups"] or creator not in value["computers"]:
                raise ApprovalError()
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def hold_restored(directory):
    store = ConnectedRoleStore(directory / FILENAME)
    current = store.read()

    def hold(value):
        value.update(restore_pending=True, auto_approve=False)
        for row in value["computers"].values():
            row["approved"] = False

    # Offline restore owns this new directory exclusively; it is not a live grant.
    store.change(current["revision"], hold, lambda: None)
