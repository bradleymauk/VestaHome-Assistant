"""Test-only clock and restart commands for the real Assistant Note store owner."""

import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.note_history_store import open_installed_note
from custom_components.vestahome.note_playground import TARGET_ID
from custom_components.vestahome.schedule_store import ScheduleStore
from tests import role_fixture
from tests.schedule_due_fixture import review_due, target_change
from tests.test_note_playground import frame_with

START = datetime(2026, 12, 1, 12, tzinfo=UTC)
REOPEN = datetime(2026, 12, 2, 12, tzinfo=UTC)


async def paired_category_roundtrip(peer, *, move):
    """Use the normal HA controller against the same disposable store as WPF."""
    from custom_components.vestahome.connected_library_wire import dispatch
    from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
    from tests.gateway_interop_connected import Fence

    host = peer.library.connected_library
    actor = ServerActor(None, "synthetic-restore-admin", "synthetic-restore-token", True)

    def verify():
        def read(op, *, product=True, **fields):
            request = (
                dict(version=2, product="Note", op=op, **fields)
                if product
                else dict(version=2, op=op, **fields)
            )
            result = dispatch(host.repository, host.authority, actor, json.dumps(request), Fence())
            return json.loads(result)["result"]

        groups = read("categories", limit=64)["entries"]
        destination = next(row["id"] for row in groups if row["name"] == "Note interop category")
        row = read("items", category_id=destination)["entries"][0]
        identity = row["id"]
        frame = read("get", identity=identity)["message"]
        flagship = read("items", product=False)["entries"]
        assert all(entry["id"] != identity for entry in flagship)
        if move:
            policy = read("policy", product=False)
            change = dict(
                command="move",
                generation=policy["generation"],
                collection=policy["collection"],
                arguments=dict(
                    identity=identity, revision=row["revision"], category_id=SAVED_CATEGORY_ID
                ),
            )
            approval = read("prepare", **change)
            receipt = read(
                "execute",
                **change,
                token=approval["token"],
                confirmed=approval["confirmation_required"],
            )
            assert read("reconcile", token=approval["token"]) == receipt
            assert read("items", product=False)["entries"] == flagship
            assert not read("items", category_id=destination)["entries"]
            groups = read("categories", limit=64)["entries"]
        counts = {group["id"]: int(group["active_count"]) for group in groups}
        return dict(
            identity=identity,
            frame=frame,
            source_count=counts[SAVED_CATEGORY_ID],
            destination_count=counts[destination],
        )

    return await peer.fixture.execute(verify)


def reopen_settings(peer, settings):
    if settings is None:
        return
    from custom_components.vestahome.gateway_shared_settings import SharedSettingsGateway
    from custom_components.vestahome.shared_settings_host import SharedSettingsHost

    # The peer's Settings fixture has its own disposable sidecar.
    peer.library.shared_settings = SharedSettingsGateway(
        SharedSettingsHost(settings.host.store, peer.fixture.execute),
        lambda: peer.settings_binding,
        settings.zones,
    )


async def reopen_note(peer):
    """Reopen SQLite participants without discarding HA's synthetic registry."""
    note = await open_installed_note(peer.library.service)
    native = getattr(peer, "note_native_registry", None)
    if native is not None:
        from custom_components.vestahome.board_management import note_device

        note.native_area = lambda: note_device(native.capture())[1]
    peer.library.note_playground = note
    return note


async def step(peer, operation):
    if operation == "grant-client-admin":
        roles = peer.library.connected_library.authority.store

        def grant():
            value = roles.read()
            group = value["computers"]["client-a"]["group"]
            role_fixture.set_role(
                roles, value["revision"], group, "Admin", before_commit=lambda: None
            )

        await peer.fixture.execute(grant)
        return {"role": "Admin"}
    note = peer.library.note_playground
    if operation == "note-profile":
        from tests.note_history_fixture import edit_note_profile, note_editor

        editor = note_editor(note)
        native = peer.note_native_registry = editor.management.native
        native.area_registry.async_list_areas()[1].id = "office"
        await edit_note_profile(editor, "White", "office")
        return await note.snapshot() | {"committed": True}
    elif operation == "note-library-reopen":
        return await reopen_current_library(peer)
    elif operation in {"note-paired-inspect", "note-paired-move-back"}:
        return await paired_category_roundtrip(peer, move=operation == "note-paired-move-back")
    elif operation == "note-private-source":
        from custom_components.vestahome.connected_library_wire import dispatch
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
        from custom_components.vestahome.domain.library import LibraryError
        from custom_components.vestahome.domain.message import NoteMessage
        from tests.gateway_interop_connected import Fence

        host = peer.library.connected_library
        actor = ServerActor("private-source-peer", "private-source-user", "private-source-token")

        def seed():
            roles = host.authority.store

            def enroll(value):
                group = str(uuid4())
                value["groups"][group] = "User"
                value["computers"][actor.client] = dict(
                    user=actor.user, token=actor.token, group=group, approved=True
                )

            roles.change(roles.read()["revision"], enroll, Fence().claim)

            def send(op, **fields):
                scope = {} if op == "policy" else {"product": "Note"}
                payload = json.dumps(dict(version=2, op=op, **scope, **fields))
                return json.loads(
                    dispatch(host.repository, host.authority, actor, payload, Fence())
                )["result"]

            policy = send("policy")
            change = dict(
                command="create",
                collection=policy["collection"],
                generation=policy["generation"],
                arguments=dict(
                    name="Other group private Rotation source",
                    category_id=SAVED_CATEGORY_ID,
                    message=NoteMessage.blank().to_data(),
                    private=True,
                ),
            )
            approval = send("prepare", **change)
            receipt = send(
                "execute",
                **change,
                token=approval["token"],
                confirmed=approval["confirmation_required"],
            )
            return {"identity": receipt["references"][0][0]}

        try:
            return await peer.fixture.execute(seed)
        except LibraryError as error:
            return {"error": error.code}
    elif operation in {"note-page-seed", "note-page-peer-write"}:
        from custom_components.vestahome.connected_library_wire import dispatch
        from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
        from tests.gateway_interop_connected import Fence

        host = peer.library.connected_library
        fixture = peer.fixture
        seed = operation == "note-page-seed"
        write_name = f"Paired paging peer write {uuid4().hex}"
        actor = (
            ServerActor("client-a", fixture.user.id, fixture.token.id)
            if seed
            else ServerActor(None, "synthetic-restore-admin", "synthetic-restore-token", True)
        )

        def populate():
            def send(op, **fields):
                payload = json.dumps(dict(version=2, product="Note", op=op, **fields))
                return json.loads(
                    dispatch(host.repository, host.authority, actor, payload, Fence())
                )["result"]

            for index in range(33 if seed else 1):
                policy = json.loads(
                    dispatch(
                        host.repository,
                        host.authority,
                        actor,
                        '{"version":2,"op":"policy"}',
                        Fence(),
                    )
                )["result"]
                request = dict(
                    command="create",
                    generation=policy["generation"],
                    collection=policy["collection"],
                    arguments=dict(
                        category_id=SAVED_CATEGORY_ID,
                        name=f"Paired paging seed {index:02}" if seed else write_name,
                        message=frame_with("Heart").to_data(),
                    ),
                )
                token = send("prepare", **request)["token"]
                send("execute", **request, token=token, confirmed=True)

        await fixture.execute(populate)
        return {"changed": True, "name": write_name}
    elif operation == "note-schedule-ready":
        from custom_components.vestahome.schedule_runtime import ScheduleRuntime

        host = peer.library.connected_library
        roles = await peer.fixture.execute(host.authority.store.read)
        group = roles["computers"]["client-a"]["group"]
        if roles["groups"][group] != "User":
            raise AssertionError("The paired Note schedule fixture requires an ordinary User.")
        controller = ServerActor(None, "synthetic-schedule-admin", "synthetic-schedule-token", True)

        async def settings_command(op, **values):
            payload = json.dumps(dict(version=2, op=op, **values))
            return json.loads(await host.request(controller, payload, lambda: None))["result"]

        # UTC is available in the Windows Python fixture without a native tzdb.
        policy = await settings_command("quiet_hours")
        if policy["quiet_hours"]["time_zone"] != "UTC":
            await settings_command(
                "quiet_hours_update",
                collection=policy["collection"],
                revision=policy["revision"],
                operation=str(uuid4()),
                quiet_hours=policy["quiet_hours"] | {"time_zone": "UTC"},
            )
        current = await note.snapshot()
        if not current["visible"]:
            await note.set_preferences(current["revision"], visible=True)
        peer.library.scheduler = ScheduleRuntime(
            peer.library.service, lambda _identity: None, lambda: "UTC"
        )
    elif operation == "note-schedule-seed":
        current = await note.schedules()
        for local, repeat, frame in (
            ("2026-12-01T12:01", "once", frame_with("Red")),
            ("2026-12-01T12:02", "daily", frame_with("Blue")),
        ):
            current = await target_change(
                note,
                current["revision"],
                "create",
                START,
                local=local,
                repeat=repeat,
                timezone="UTC",
                proposed=frame,
            )
    elif operation == "note-schedule-restart":
        note = await reopen_note(peer)
        await review_due(note, REOPEN, started=REOPEN)
    elif operation == "note-schedule-show":
        current = await note.snapshot()
        await note.set_preferences(current["revision"], visible=True)
        await review_due(note, REOPEN, started=REOPEN)
    elif operation == "note-schedule-resume":
        current = await note.schedules()
        once = next(row["id"] for row in current["entries"] if row["repeat"] == "once")
        daily = next(row["id"] for row in current["entries"] if row["repeat"] == "daily")
        if any(row["target"] != TARGET_ID for row in current["entries"]):
            raise AssertionError("A captured target was changed while hidden.")
        try:
            await target_change(note, current["revision"], "resume", REOPEN, row_id=once)
        except ScheduleError as error:
            if error.code != "note_schedule_future_required":
                raise
        else:
            raise AssertionError("An expired one-time occurrence was accepted.")
        await target_change(note, current["revision"], "resume", REOPEN, row_id=daily)
        await review_due(note, REOPEN, started=REOPEN)
    elif operation == "note-schedule-due":
        due = REOPEN.replace(minute=2)
        await review_due(note, due, started=REOPEN)
        current = await note.schedules()
        await review_due(note, due, started=REOPEN)
        if await note.schedules() != current or (await note.read())[0] != frame_with("Blue"):
            raise AssertionError("A settled occurrence was applied again.")
        await target_change(
            note,
            current["revision"],
            "create",
            due,
            local="2026-12-02T12:03",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("Red"),
        )
        overdue = REOPEN.replace(minute=5)
        await review_due(note, overdue, started=REOPEN)
        terminal = await note.schedules()
        missed = next(row["id"] for row in terminal["entries"] if row["state"] == "missed")
        try:
            await target_change(
                note,
                terminal["revision"],
                "resume",
                overdue,
                row_id=missed,
                local="2026-12-02T12:06",
            )
        except ScheduleError as error:
            if error.code != "note_schedule_not_paused":
                raise
        else:
            raise AssertionError("A terminal missed occurrence was resumed.")
        note = await reopen_note(peer)
        await review_due(note, overdue.replace(minute=6), started=overdue)
        if await note.schedules() != terminal or (await note.read())[0] != frame_with("Blue"):
            raise AssertionError("A missed occurrence was replayed.")
    else:
        raise AssertionError("Unknown Note fixture operation.")
    return await note.schedules()


async def reopen_current_library(peer):
    from tests.gateway_interop_connected import current

    fixture = peer.fixture
    directory = peer.library.connected_library.repository.database._path.parent
    settings = peer.library.shared_settings
    for unsubscribe in tuple(fixture.connection.subscriptions.values()):
        unsubscribe()
    await asyncio.sleep(0)
    fixture.connection.subscriptions.clear()
    await peer.library.async_stop(None)
    history_path = directory / "publication.sqlite3"
    history = HistoryInstallation(history_path)
    peer.library = LibraryHost(
        InstallationRepository(directory / "library.sqlite3"),
        fixture.execute,
        history=history,
        schedules=ScheduleStore(history_path, history=history),
    )
    fixture.hass.data[DATA_KEY] = peer.library
    await peer.library.async_start()
    await peer.library.async_attach_existing_connected(current)
    if peer.library.error is not None or not peer.library.connected_required:
        raise AssertionError("Normal Library startup did not admit the fresh-schema store.")
    reopen_settings(peer, settings)
    await reopen_note(peer)
    return {"schema_version": peer.library.connected_library.repository.schema_version}
