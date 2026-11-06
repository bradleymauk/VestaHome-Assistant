"""Disposable connected-v2 setup for the existing bounded stdio peer only."""

import json
from uuid import UUID, uuid4

from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository


def current():
    """Trusted test setup fence; gateway reads still use actual Resume authority."""


class Fence:
    def claim(self):
        current()


async def setup(peer):
    if peer.library.connected_library is not None:
        raise ValueError("fixture_connected_already_initialized")
    await peer.library.async_stop(None)
    fixture = peer.fixture

    def seed():
        directory = fixture.root / "connected"
        directory.mkdir()
        text = peer.library.service._repository.repository.text
        repository = ConnectedLibraryRepository(directory / "library.sqlite3", text)
        repository.create_fresh()
        repository.validate_startup()
        roles = ConnectedRoleStore(directory / "roles.json")
        actors = {
            "client-a": ServerActor("client-a", fixture.user.id, fixture.token.id),
            "other": ServerActor("other", "synthetic-other-user", "synthetic-other-token"),
        }

        def enroll(value):
            for client, actor in actors.items():
                group = str(uuid4())
                value["groups"][group] = "User"
                value["computers"][client] = dict(
                    user=actor.user, token=actor.token, group=group, approved=True
                )

        roles.change(0, enroll, current)
        authority = ConnectedAuthority(roles)

        def request(client, op, **values):
            if op in {"prepare", "execute"}:
                values["collection"] = request(client, "policy")["collection"]
            return json.loads(
                dispatch(
                    repository,
                    authority,
                    actors[client],
                    json.dumps(dict(version=2, op=op, **values)),
                    Fence(),
                )
            )["result"]

        def execute(client, command, arguments):
            generation = request(client, "policy")["generation"]
            prepared = request(
                client, "prepare", command=command, arguments=arguments, generation=generation
            )
            return request(
                client,
                "execute",
                command=command,
                arguments=arguments,
                generation=generation,
                token=prepared["token"],
                confirmed=True,
            )

        def board(client, name, tags, private=False):
            result = execute(
                client,
                "create",
                dict(
                    name=name,
                    category_id=SAVED_CATEGORY_ID,
                    message=json.loads(LogicalMessage.blank().to_json()),
                    private=private,
                ),
            )
            identity = result["references"][0][0]
            item = request(client, "get", identity=identity)
            execute(
                client, "set_tags", dict(identity=identity, revision=item["revision"], tags=tags)
            )
            return identity

        return roles, request, execute, board

    # Keep each executor admission within the existing five-second bound. This
    # fixture performs several independent, fully validated SQL operations;
    # grouping all of them into one call made setup depend on host disk speed.
    roles, request, execute, board = await fixture.execute(seed)
    first = await fixture.execute(lambda: board("client-a", "Metadata first", ["Straße", "Common"]))
    second = await fixture.execute(lambda: board("client-a", "Metadata second", ["Common"]))
    hidden = await fixture.execute(
        lambda: board("other", "Metadata private", ["SecretOnly"], private=True)
    )

    def seed_rotation():
        rotation = str(uuid4())
        definition = rotation_json.to_data(
            BoardRotation(
                tuple(RotationEntry(uuid4(), UUID(first), LogicalMessage.blank()) for _ in range(2))
            )
        )
        execute(
            "client-a",
            "rotation_save",
            dict(
                identity=rotation,
                revision="0",
                name="Metadata rotation",
                category_id=ROOT_ID,
                definition=definition,
                tags=["RotationOnly"],
            ),
        )
        return dict(
            collection=request("client-a", "policy")["collection"],
            first=first,
            second=second,
            hidden=hidden,
            rotation=rotation,
        )

    result = await fixture.execute(seed_rotation)
    peer.library = LibraryHost(
        InstallationRepository(roles.path.with_name("library.sqlite3")), fixture.execute
    )
    fixture.hass.data[DATA_KEY] = peer.library
    await peer.library.async_start()
    if peer.library.error is not None:
        raise ValueError("fixture_connected_unavailable")
    await peer.library.async_attach_connected_library(roles, current)
    return result
