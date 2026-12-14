"""Role authority participant in a sealed content bundle, never credentials."""

import json
import sqlite3
from contextlib import closing

from .connected_role_rows import ROLE_DATABASE
from .connected_role_store import ConnectedRoleStore
from .gateway_approvals import ApprovalError

MARKER = "roles.registered"


def snapshot(directory):
    store = ConnectedRoleStore(directory / ROLE_DATABASE)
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
