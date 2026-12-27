"""Disposable connected-v2 setup for the existing bounded stdio peer only."""

import json
from uuid import UUID, uuid4

from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_library_commands import ConnectedCommands
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from custom_components.vestahome.domain.values import LOGICAL_VALUES
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_installation import (
    InstallationRepository,
    packaged_catalog,
)
from custom_components.vestahome.note_history_store import open_installed_note
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.catalog_fixture import catalog_installation, fixture_catalog
from tests.test_history_repository import capture


def current():
    """Trusted test setup fence; gateway reads still use actual Resume authority."""


class Fence:
    def claim(self):
        current()


async def setup_release_color_field(peer):
    """Pair against a disposable current-schema release store and its actual manifest."""
    await peer.library.async_stop(None)
    fixture = peer.fixture
    path = fixture.root / "release" / "library.sqlite3"
    repository = InstallationRepository(path)
    peer.library = LibraryHost(repository, fixture.execute)
    fixture.hass.data[DATA_KEY] = peer.library
    await peer.library.async_start()
    if peer.library.error is not None:
        raise ValueError("fixture_connected_unavailable")
    roles = ConnectedRoleStore(path.with_name("roles.sqlite3"))

    def authorize():
        group = str(uuid4())

        def enroll(value):
            value["groups"][group] = "User"
            value["computers"]["client-a"] = dict(
                user=fixture.user.id, token=fixture.token.id, group=group, approved=True
            )

        roles.change(roles.read()["revision"], enroll, current)
        return repository.validate_startup().collection_id

    collection = await fixture.execute(authorize)
    await peer.library.async_attach_connected_library(roles, current)
    return {"collection": collection}


async def setup(peer, delta_boards=None, metadata_rotations=0, *, current_schema=False):
    if peer.library.connected_library is not None:
        raise ValueError("fixture_connected_already_initialized")
    await peer.library.async_stop(None)
    fixture = peer.fixture
    live_repository = None

    def seed():
        directory = fixture.root / "connected"
        text = packaged_catalog() if current_schema else fixture_catalog()
        directory.mkdir()
        repository = ConnectedLibraryRepository(directory / "library.sqlite3", text)
        repository.create_fresh()
        repository.validate_startup()
        roles = ConnectedRoleStore(directory / "roles.sqlite3")
        actors = {
            "browser": ServerActor(None, "synthetic-browser", "synthetic-browser-session", True),
            "client-a": ServerActor("client-a", fixture.user.id, fixture.token.id),
            "other": ServerActor("other", "synthetic-other-user", "synthetic-other-token"),
        }
        primary_name = (
            "Note Reviewer" if current_schema else ("界" * 100 if delta_boards else "Codex")
        )

        def enroll(value):
            for client, actor in actors.items():
                if client == "browser":
                    continue
                group = str(uuid4())
                value["groups"][group] = (
                    "Admin"
                    if (delta_boards is not None or metadata_rotations) and client == "client-a"
                    else "User"
                )
                value["computers"][client] = dict(
                    user=actor.user, token=actor.token, group=group, approved=True
                )
                if current_schema or metadata_rotations or delta_boards:
                    value.setdefault("customizations", {})[group] = dict(
                        name=primary_name if client == "client-a" else "Peer",
                        accent="#3B82F6",
                        preview="Realistic",
                    )

        roles.change(0, enroll, current)
        authority = ConnectedAuthority(roles)

        def request(client, op, **values):
            if op in {"prepare", "execute"}:
                values["collection"] = request(client, "policy")["collection"]
            return json.loads(
                dispatch(
                    live_repository or repository,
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

        if delta_boards is not None:
            execute("client-a", "add_category", {"name": "Delta one"})
            execute("client-a", "add_category", {"name": "Delta two"})
            if delta_boards:
                access = authority.capture(actors["client-a"])

                def populate(catalog):
                    commands = ConnectedCommands(
                        catalog, access, new_id=repository.new_id, now=repository.now
                    )
                    longest = max(LOGICAL_VALUES, key=len)
                    message = LogicalMessage(
                        tuple(tuple(longest for _ in range(22)) for _ in range(6))
                    )
                    for index in range(delta_boards):
                        arguments = dict(
                            name="界" * 77 + f"{index:03d}",
                            category_id=SAVED_CATEGORY_ID,
                            message=message,
                        )
                        commands.admit("create", arguments)
                        commands.execute("create", arguments)

                repository._transaction(populate, write=True, before_commit=current, access=access)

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

    def seed_rotation(index=None):
        rotation = str(uuid4())
        client = "other" if index is not None and index % 2 else "client-a"
        definition = rotation_json.to_data(
            BoardRotation(
                tuple(RotationEntry(uuid4(), UUID(first), LogicalMessage.blank()) for _ in range(2))
            )
        )
        execute(
            client,
            "rotation_save",
            dict(
                identity=rotation,
                revision="0",
                name="Metadata rotation" if index is None else f"Metadata rotation {index}",
                category_id=ROOT_ID,
                definition=definition,
                tags=["RotationOnly"]
                if index is not None
                else ["RotationOnly", "Café", "東京", "Été", "Straße"],
                private=index is not None and index % 3 == 0,
            ),
        )
        if index == 0:
            execute(client, "rotation_delete", dict(identity=rotation, revision="1"))
        return dict(
            collection=request("client-a", "policy")["collection"],
            first=first,
            second=second,
            hidden=hidden,
            rotation=rotation,
        )

    result = await fixture.execute(seed_rotation)
    for index in range(metadata_rotations):
        await fixture.execute(lambda index=index: seed_rotation(index))
    history_path = roles.path.with_name("publication.sqlite3")
    history = HistoryInstallation(history_path) if current_schema else None
    schedules = ScheduleStore(history_path, history=history) if history is not None else None
    peer.library = LibraryHost(
        (
            InstallationRepository(roles.path.with_name("library.sqlite3"))
            if current_schema
            else catalog_installation(roles.path.with_name("library.sqlite3"))
        ),
        fixture.execute,
        history=history,
        schedules=schedules,
    )
    fixture.hass.data[DATA_KEY] = peer.library
    await peer.library.async_start()
    if peer.library.error is not None:
        raise ValueError("fixture_connected_unavailable")
    await peer.library.async_attach_connected_library(roles, current)
    if history is not None:
        peer.library.note_playground = await open_installed_note(peer.library.service)
        await fixture.execute(
            lambda: history.append(capture(1, source="playground"), PublishStatus.ACKNOWLEDGED, 0)
        )
    if delta_boards is not None:
        live_repository = peer.library.connected_library.repository
        peer.peer_library_write = execute
        peer.peer_library_read = request

        def fault(kind):
            if kind == "history":
                with live_repository.peer_changes_lock:
                    live_repository.peer_changes.clear()
            else:

                def downgrade(value):
                    group = value["computers"]["client-a"]["group"]
                    value["groups"][group] = "User"

                roles.change(roles.read()["revision"], downgrade, current)
            return {}

        peer.peer_library_fault = fault
    return result
