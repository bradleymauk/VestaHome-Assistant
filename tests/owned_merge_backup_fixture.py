"""Synthetic paired computer and current Library merge commands."""

import json
from uuid import uuid4

from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.owned_merge import board
from tests.test_connected_library import Fence
from tests.test_owned_merge import bound_operation

ACTOR = ServerActor("backup-computer", "backup-user", "backup-token")


def authority(repository):
    return ConnectedAuthority(
        ConnectedRoleStore(repository.database._path.with_name("roles.sqlite3"))
    )


def enroll(repository):
    store = authority(repository).store
    group = str(uuid4())

    def add(policy):
        policy["groups"][group] = "User"
        policy["computers"][ACTOR.client] = dict(
            user=ACTOR.user, token=ACTOR.token, approved=True, group=group
        )

    store.change(store.read()["revision"], add, lambda: None)


def proposal(collection):
    return dict(
        version=2,
        op="merge_apply",
        collection=collection,
        source=str(uuid4()),
        kind="board",
        identity=str(uuid4()),
        operation=bound_operation(ACTOR.client),
        entry=dict(
            name="Imported board",
            category="Saved",
            category_origin=None,
            captured_utc="2026-10-01T12:00:00.0000000Z",
            deleted=False,
            deleted_utc=None,
            creator="self",
            message=LogicalMessage.blank().to_data(),
        ),
    )


def original_request(value, operation="merge_original"):
    return {key: field for key, field in value.items() if key != "entry"} | {"op": operation}


def exchange(repository, value):
    fence = Fence()
    captured = dispatch(repository, authority(repository), ACTOR, json.dumps(value), fence)
    return board(repository, captured.access, captured.request, fence.claim)
