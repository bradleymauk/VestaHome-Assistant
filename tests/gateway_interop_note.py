"""Test-only clock and restart commands for the real Assistant Note store owner."""

import asyncio
import json
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from io import StringIO
from shutil import copyfile
from unittest.mock import patch
from uuid import uuid4

from custom_components.vestahome import content_backup
from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.domain.publication import PublishStatus
from custom_components.vestahome.domain.scheduling import ScheduleError
from custom_components.vestahome.history_installation import HistoryInstallation
from custom_components.vestahome.library_host import DATA_KEY, LibraryHost
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.note_backup import backup_note, restore_note
from custom_components.vestahome.note_playground import STORAGE_KEY, TARGET_ID, NotePlayground
from custom_components.vestahome.schedule_store import ScheduleStore
from tests.test_history_repository import capture
from tests.test_note_playground import FileStore, frame_with

START = datetime(2026, 12, 1, 12, tzinfo=UTC)
REOPEN = datetime(2026, 12, 2, 12, tzinfo=UTC)
RESTORE_CHECK = REOPEN.replace(minute=7) + timedelta(days=1)


class WrappedNoteStore(FileStore):
    """Model the HA Store envelope while keeping the disposable peer independent."""

    async def async_load(self):
        return (await super().async_load())["data"]

    async def async_save(self, data):
        await super().async_save(
            {"version": 1, "minor_version": 1, "key": STORAGE_KEY, "data": data}
        )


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


async def step(peer, operation):
    note = peer.library.note_playground
    if operation == "note-profile":
        current = await note.snapshot()
        return await note.set_preferences(
            current["revision"], profile={"appearance": "White", "area_id": "office"}
        )
    if operation == "note-history-enable":
        from custom_components.vestahome.note_history_store import (
            NoteHistoryStore,
            open_installed_note,
        )
        from tests.note_history_fixture import prepare_offline_candidate

        payload = await note._store.async_load()
        roles = peer.library.connected_library.authority.store
        directory = roles.path.parent
        history = HistoryInstallation(directory / "history.sqlite3")
        schedules = ScheduleStore(directory / "schedules.sqlite3")

        def prepare():
            history.initialize()
            history.append(capture(1, source="playground"), PublishStatus.ACKNOWLEDGED, 0)
            prepare_offline_candidate(history.repository, payload)
            schedules.initialize()
            NoteHistoryStore(history.repository, schedules).migrate_shared_schedules()

            def profile(value):
                group = value["computers"]["client-a"]["group"]
                value.setdefault("customizations", {})[group] = dict(
                    name="Note Reviewer", accent="#3B82F6", preview="Realistic"
                )

            roles.change(roles.read()["revision"], profile, lambda: None)

        await peer.fixture.execute(prepare)
        peer.library.service._history = history
        peer.library.service._schedules = schedules
        note = peer.library.note_playground = await open_installed_note(peer.library.service)
    elif operation == "note-preferences-admin":
        roles = peer.library.connected_library.authority.store

        def grant():
            value = roles.read()
            group = value["computers"]["client-a"]["group"]
            roles.set_role(value["revision"], group, "Admin", before_commit=lambda: None)

        await peer.fixture.execute(grant)
    elif operation == "note-preferences-reopen":
        from custom_components.vestahome.note_history_store import open_installed_note

        note = peer.library.note_playground = await open_installed_note(peer.library.service)
    elif operation == "note-mixed-restore":
        from custom_components.vestahome.note_history_store import open_installed_note
        from tests.gateway_interop_connected import current

        fixture = peer.fixture
        settings = peer.library.shared_settings
        directory = peer.library.connected_library.authority.store.path.parent
        archive, restored = (
            fixture.root / "mixed-note-archive",
            fixture.root / "mixed-note-restored",
        )
        for unsubscribe in tuple(fixture.connection.subscriptions.values()):
            unsubscribe()
        await asyncio.sleep(0)
        fixture.connection.subscriptions.clear()
        await peer.library.async_stop(None)

        def restore():
            content_backup.backup(directory, archive)
            identity = content_backup.restore_backup(archive, restored)
            content_backup.activate_restore(restored, identity, confirm=True)

        await fixture.execute(restore)
        peer.library = LibraryHost(
            InstallationRepository(restored / "library.sqlite3"),
            fixture.execute,
            history=HistoryInstallation(restored / "history.sqlite3"),
            schedules=ScheduleStore(restored / "schedules.sqlite3"),
        )
        fixture.hass.data[DATA_KEY] = peer.library
        await peer.library.async_start()
        await peer.library.async_attach_existing_connected(current)
        reopen_settings(peer, settings)
        note = peer.library.note_playground = await open_installed_note(peer.library.service)
        host = peer.library.connected_library
        roles = host.authority.store
        value = await fixture.execute(roles.read)
        if not value["restore_pending"] or value["computers"]["client-a"]["approved"]:
            raise AssertionError("Restored roles admitted a computer before review.")
        controller = ServerActor(None, "synthetic-restore-admin", "synthetic-restore-token", True)

        async def manage(op, **values):
            payload = json.dumps(dict(version=2, op=op, **values))
            return json.loads(await host.request(controller, payload, current))["result"]

        released = await manage(
            "computer_restore_review", revision=str(value["revision"]), confirmed=True
        )
        if released["fresh_approval_required"] is not True:
            raise AssertionError("Restore review skipped fresh approval.")
        review = await manage(
            "computer_review", kind="approve", source="client-a", target="client-a"
        )
        await manage("computer_commit", operation=str(uuid4()), review=review, confirmed=True)
        _, records = await peer.library.service.async_history_metadata()
        if sum(row.target_id != TARGET_ID for row in records) != 1:
            raise AssertionError("The Flagship History row did not survive the mixed restore.")
        return {"restored": True}
    elif operation in {
        "note-product-library-failed-cutover",
        "note-product-library-rollback",
        "note-product-library",
        "note-product-library-reopen",
    }:
        return await product_library(peer, operation)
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
            current = await note.change_schedule(
                current["revision"],
                "create",
                START,
                local=local,
                repeat=repeat,
                timezone="UTC",
                proposed=frame,
            )
    elif operation == "note-schedule-restart":
        note = peer.library.note_playground = NotePlayground(
            FileStore(peer.fixture.root / "assistant-note.json")
        )
        await note.dispatch_schedules(REOPEN, started=REOPEN)
    elif operation == "note-schedule-show":
        current = await note.snapshot()
        await note.set_preferences(current["revision"], visible=True)
        await note.dispatch_schedules(REOPEN, started=REOPEN)
    elif operation == "note-schedule-resume":
        current = await note.schedules()
        once = next(row["id"] for row in current["entries"] if row["repeat"] == "once")
        daily = next(row["id"] for row in current["entries"] if row["repeat"] == "daily")
        if any(row["target"] != TARGET_ID for row in current["entries"]):
            raise AssertionError("A captured target was changed while hidden.")
        try:
            await note.change_schedule(current["revision"], "resume", REOPEN, row_id=once)
        except ScheduleError as error:
            if error.code != "note_schedule_future_required":
                raise
        else:
            raise AssertionError("An expired one-time occurrence was accepted.")
        await note.change_schedule(current["revision"], "resume", REOPEN, row_id=daily)
        await note.dispatch_schedules(REOPEN, started=REOPEN)
    elif operation == "note-schedule-due":
        due = REOPEN.replace(minute=2)
        await note.dispatch_schedules(due, started=REOPEN)
        current = await note.schedules()
        await note.dispatch_schedules(due, started=REOPEN)
        if await note.schedules() != current or (await note.read())[0] != frame_with("Blue"):
            raise AssertionError("A settled occurrence was applied again.")
        await note.change_schedule(
            current["revision"],
            "create",
            due,
            local="2026-12-02T12:03",
            repeat="once",
            timezone="UTC",
            proposed=frame_with("Red"),
        )
        overdue = REOPEN.replace(minute=5)
        await note.dispatch_schedules(overdue, started=REOPEN)
        terminal = await note.schedules()
        missed = next(row["id"] for row in terminal["entries"] if row["state"] == "missed")
        try:
            await note.change_schedule(
                terminal["revision"], "resume", overdue, row_id=missed, local="2026-12-02T12:06"
            )
        except ScheduleError as error:
            if error.code != "note_schedule_not_paused":
                raise
        else:
            raise AssertionError("A terminal missed occurrence was resumed.")
        note = peer.library.note_playground = NotePlayground(
            FileStore(peer.fixture.root / "assistant-note.json")
        )
        await note.dispatch_schedules(overdue.replace(minute=6), started=overdue)
        if await note.schedules() != terminal or (await note.read())[0] != frame_with("Blue"):
            raise AssertionError("A missed occurrence was replayed.")
    elif operation == "note-snapshot-restore":
        now = REOPEN.replace(minute=6)
        current = await note.schedules()
        await note.change_schedule(
            current["revision"],
            "create",
            now,
            local="2026-12-02T12:07",
            repeat="daily",
            timezone="UTC",
            proposed=frame_with("Red"),
        )
        # Capture the source after its normal tick has ordered the rows.
        await note.dispatch_schedules(now, started=now)
        current = await note.snapshot()
        favorite = await note.set_preferences(current["revision"], favorite=True)
        expected = await note.schedules()
        if {row["state"] for row in expected["entries"]} != {"active", "paused", "missed"}:
            raise AssertionError("The backup must contain active, paused, and missed schedules.")
        root = peer.fixture.root
        source, bundle = root / STORAGE_KEY, root / "assistant-note-backup.json"
        restored = root / "restored-assistant-note.json"
        payload = await FileStore(root / "assistant-note.json").async_load()
        await WrappedNoteStore(source).async_save(payload)
        original = source.read_bytes()
        backup_note(source, bundle)
        if restore_note(bundle, restored) != 1 or source.read_bytes() != original:
            raise AssertionError("Note restore did not pause the active schedule safely.")
        note = peer.library.note_playground = NotePlayground(WrappedNoteStore(restored))
        await note.dispatch_schedules(RESTORE_CHECK, started=RESTORE_CHECK)
        expected["revision"] += 1
        expected["entries"] = [
            row | {"state": "paused"} if row["state"] == "active" else row
            for row in expected["entries"]
        ]
        expected_snapshot = {
            field: value for field, value in favorite.items() if field != "committed"
        } | {"revision": favorite["revision"] + 1}
        if await note.schedules() != expected or await note.snapshot() != expected_snapshot:
            raise AssertionError("Restoring the Note snapshot changed content or replayed work.")
    elif operation == "note-snapshot-resume":
        before = await note.snapshot()
        schedules = await note.schedules()
        row = next(row for row in schedules["entries"] if row["local"] == "2026-12-02T12:07")
        if row["state"] != "paused":
            raise AssertionError("The restored schedule resumed without explicit approval.")
        resumed = await note.change_schedule(
            schedules["revision"], "resume", RESTORE_CHECK, row_id=row["id"]
        )
        next_row = next(entry for entry in resumed["entries"] if entry["id"] == row["id"])
        next_due = datetime.fromisoformat(next_row["local"]).replace(tzinfo=UTC)
        if next_due <= RESTORE_CHECK or (await note.snapshot())["frame"] != before["frame"]:
            raise AssertionError("Resume replayed an expired occurrence.")
        await note.dispatch_schedules(next_due, started=RESTORE_CHECK)
        settled = await note.snapshot()
        await note.dispatch_schedules(next_due, started=RESTORE_CHECK)
        if settled["frame"] != frame_with("Red").to_data() or await note.snapshot() != settled:
            raise AssertionError("The explicitly resumed occurrence did not settle exactly once.")
    else:
        raise AssertionError("Unknown Note fixture operation.")
    return await note.schedules()


def _maintenance(command, directory, workspace, *options, expected_exit=0):
    from custom_components.vestahome.content_admin import main

    output = StringIO()
    with redirect_stdout(output):
        result = main(
            [
                command,
                "--directory",
                str(directory),
                "--workspace",
                str(workspace),
                "--host-stopped",
                "--clients-closed",
                *options,
            ]
        )
    if result != expected_exit:
        raise AssertionError(f"Unexpected exit from offline {command}.")
    return json.loads(output.getvalue())


def _product_cutover(source, directory, workspace, *, fail=False, rollback=False):
    from custom_components.vestahome import note_library_upgrade as upgrade

    if not rollback:
        directory.mkdir()
        for name in (
            *upgrade.MEMBERS,
            "history.sqlite3",
            "history.sqlite3.registered",
            "schedules.sqlite3",
            "schedules.registered",
            content_backup.RESTORE_HOLD,
        ):
            if (source / name).is_file():
                copyfile(source / name, directory / name)

    original = {name: (directory / name).read_bytes() for name in upgrade.MEMBERS}
    if rollback:
        plan = (workspace / upgrade.MANIFEST).read_bytes()
        import hashlib

        plan_id = hashlib.sha256(plan).hexdigest()
    else:
        plan_id = _maintenance("stage-note-library", directory, workspace)["plan_id"]
    options = ("--plan-id", plan_id, "--confirm")
    if fail:
        with patch.object(upgrade.os, "replace", side_effect=PermissionError):
            refusal = _maintenance(
                "upgrade-note-library", directory, workspace, *options, expected_exit=2
            )
        if refusal["error"] != "content_backup_unavailable":
            raise AssertionError("Synthetic file replacement did not fail as expected.")
    else:
        applied = _maintenance("upgrade-note-library", directory, workspace, *options)
        if applied["result"] != "note_library_upgraded" or applied["schema_version"] != 9:
            raise AssertionError("The paired rehearsal did not commit schema nine.")
        if rollback:
            restored = _maintenance("rollback-note-library", directory, workspace, *options)
            if restored["result"] != "note_library_rolled_back":
                raise AssertionError("The paired rehearsal did not roll back.")
    unchanged = upgrade.MEMBERS if fail or rollback else upgrade.ROLES
    if any((directory / name).read_bytes() != original[name] for name in unchanged):
        raise AssertionError("Cutover changed an original or role file that should be preserved.")


async def product_library(peer, operation):
    from custom_components.vestahome.note_history_store import open_installed_note
    from tests.gateway_interop_connected import current

    fixture = peer.fixture
    source = peer.library.connected_library.repository.database._path.parent
    failed_case = operation in {
        "note-product-library-failed-cutover",
        "note-product-library-rollback",
    }
    directory = fixture.root / ("paired-note-rollback" if failed_case else "paired-note-product")
    workspace = fixture.root / (directory.name + "-workspace")
    for unsubscribe in tuple(fixture.connection.subscriptions.values()):
        unsubscribe()
    await asyncio.sleep(0)
    fixture.connection.subscriptions.clear()
    settings = peer.library.shared_settings
    await peer.library.async_stop(None)
    if operation != "note-product-library-reopen":
        await fixture.execute(
            lambda: _product_cutover(
                source,
                directory,
                workspace,
                fail=operation == "note-product-library-failed-cutover",
                rollback=operation == "note-product-library-rollback",
            )
        )
    selector = InstallationRepository(
        directory / "library.sqlite3", connected_fresh=True, upgrade_on_start=not failed_case
    )
    peer.library = LibraryHost(
        selector,
        fixture.execute,
        history=HistoryInstallation(directory / "history.sqlite3"),
        schedules=ScheduleStore(directory / "schedules.sqlite3"),
    )
    fixture.hass.data[DATA_KEY] = peer.library
    await peer.library.async_start()
    await peer.library.async_attach_existing_connected(current)
    reopen_settings(peer, settings)
    if peer.library.error is not None or not peer.library.connected_required:
        raise AssertionError("Normal Library startup did not admit the rehearsal store.")
    peer.library.note_playground = await open_installed_note(peer.library.service)
    version = peer.library.connected_library.repository.schema_version
    if version != (7 if failed_case else 10):
        raise AssertionError("Normal startup selected the wrong cutover generation.")
    return {"schema_version": version}
