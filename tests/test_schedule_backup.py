"""Offline Schedule participant checks across real, disposable content stores."""

import asyncio
import hashlib
import json
import shutil
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from custom_components.vestahome import content_backup as backup
from custom_components.vestahome.connected_library_authority import ConnectedAuthority, ServerActor
from custom_components.vestahome.connected_role_store import ConnectedRoleStore
from custom_components.vestahome.domain.assistant_playground import (
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
    assistant_playground_identity,
)
from custom_components.vestahome.domain.board_settings import VIRTUAL_NOTE_STARTUP_ENTRY_ID
from custom_components.vestahome.domain.connected_scheduling import reauthorize, reviewed_ownership
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.publication_content import encode
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.scheduling import default_quiet
from custom_components.vestahome.domain.shared_settings import SharedSettings
from custom_components.vestahome.library_installation import InstallationRepository
from custom_components.vestahome.note_history_store import NoteHistoryStore
from custom_components.vestahome.note_playground import NotePlayground
from custom_components.vestahome.publication_author import ASSISTANT_ACTOR, assistant_group
from custom_components.vestahome.schedule_store import ScheduleStore
from custom_components.vestahome.shared_settings_store import SharedSettingsStore
from tests.schedule_due_fixture import target_change
from tests.test_gateway_guarded_ledger import PollingWorkerLoop
from tests.test_scheduling import NOW, definition, request
from tests.test_shared_settings import BOARD, ZONES, profile_state

PHYSICAL_NOTE = "55555555-5555-4555-8555-555555555555"


def contents(root):
    return {
        path.relative_to(root): hashlib.sha256(path.read_bytes()).digest()
        if path.is_file()
        else None
        for path in root.rglob("*")
    }


def rotation(frame):
    return BoardRotation(tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2)))


class ScheduleBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.data = self.root / "source"
        library = InstallationRepository(self.data / "library.sqlite3")
        self.collection = library.validate_startup().collection_id
        self.store = ScheduleStore(self.data / backup.PUBLICATION_DATABASE)
        self.roles = ConnectedRoleStore(self.data / backup.ROLE_DATABASE)
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))
        self.runner = self.enterContext(asyncio.Runner(loop_factory=PollingWorkerLoop))

    async def worker(self, call):
        future = self.pool.submit(call)
        async with asyncio.timeout(10):
            while not future.done():
                await asyncio.sleep(0.001)
        return future.result()

    def connect(self, *, mixed=False):
        settings = profile_state(collection=self.collection).document()
        settings["quiet_hours"]["time_zone"] = "UTC"
        if mixed:
            settings["boards"].append(
                settings["boards"][0]
                | dict(
                    board=PHYSICAL_NOTE,
                    board_id="hardware-" + PHYSICAL_NOTE,
                    device_type="Note",
                    endpoint="http://note.synthetic.invalid:7000",
                    name="Synthetic Note",
                )
            )
        else:
            settings.update(boards=[], preferred=None)
        value = SharedSettings(json.dumps(settings).encode())
        SharedSettingsStore(self.data / "shared-settings", value.context).initialize(
            value, {BOARD, PHYSICAL_NOTE} if mixed else set(), ZONES
        )
        self.virtual_flagship = assistant_playground_identity(value.context[0])
        self.store.initialize(
            connected=dict(collection=self.collection, executor=str(uuid4()), zone="UTC")
            if mixed
            else None,
            quiet=default_quiet(),
        )

    def enroll(self, *clients):
        group = str(uuid4())

        def add(roles):
            roles["groups"][group] = "User"
            for client in clients:
                roles["computers"][client] = dict(
                    user="user_" + client, token="token_" + client, approved=True, group=group
                )

        self.roles.change(self.roles.read()["revision"], add, lambda: None)
        authority = ConnectedAuthority(self.roles)
        return [
            authority.capture(ServerActor(client, "user_" + client, "token_" + client))
            for client in clients
        ]

    def virtual_notes(self, *, native=False, paired=False, controller=False):
        adapter = NoteHistoryStore(self.store.history.repository, self.store, execute=self.worker)
        adapter.initialize_note_target()
        playground = NotePlayground(adapter)
        revision = 0

        def change(action, access, local, row_id):
            nonlocal revision
            self.runner.run(
                target_change(
                    playground,
                    revision,
                    action,
                    NOW,
                    row_id=row_id,
                    local=local,
                    repeat="once",
                    timezone="UTC",
                    proposed=NoteMessage.blank(),
                    operation=(access.actor.digest.hex() if access else "a" * 64, str(uuid4())),
                    access=access,
                    authorize=lambda _: access.reviewed_roles(),
                    decorate=(
                        lambda row: row.update(
                            ownership=reviewed_ownership(
                                access, row, action, default_quiet(), False
                            )
                        )
                    )
                    if access
                    else None,
                )
            )
            revision += 1

        if native:
            change("create", None, "2026-10-19T12:02", str(uuid4()))
        if paired:
            creator, authorizer = self.enroll("creator", "authorizer")
            identity = str(uuid4())
            change("create", creator, "2026-10-19T12:03", identity)
            # Only confirmed reauthorization makes the second computer a backup dependency.
            self.runner.run(
                target_change(
                    playground,
                    revision,
                    "reauthorize",
                    NOW,
                    row_id=identity,
                    operation=(authorizer.actor.digest.hex(), str(uuid4())),
                    access=authorizer,
                    authorize=lambda _: authorizer.reviewed_roles(),
                    decorate=lambda row: row.update(ownership=reauthorize(authorizer, row, True)),
                    confirmed=True,
                )
            )
            revision += 1
        if controller:
            actor = ServerActor(None, "ha_admin", "ha_browser", True)
            change(
                "create",
                ConnectedAuthority(self.roles).capture(actor),
                "2026-10-19T12:05",
                str(uuid4()),
            )

    def ordinary(self, target, content, client):
        if client == ASSISTANT_ACTOR:
            group = str(assistant_group(self.collection))
            actor = ServerActor(None, "ha_admin", "ha_browser", True)
        else:
            (access,) = self.enroll(client)
            group, actor = access.principal.group, access.actor

        def decorate(row):
            row["ownership"] = dict(
                group=group,
                creator=client,
                authorized_by=actor.client,
                private=True,
                approval=None,
            )
            if isinstance(content, BoardRotation):
                row.update(source_generation=0, rotation_savers={})

        command = request(
            self.store.snapshot(),
            id=str(uuid4()),
            actor=actor.digest.hex(),
            definition=definition(target=target) | {"message": encode(content)},
        )
        self.store.mutate(command, NOW, "UTC", authorize=lambda _: None, decorate=decorate)

    def verify(self):
        source = contents(self.data)
        bundle = self.root / "bundle"
        exported = backup.backup(self.data, bundle)
        self.assertEqual(backup.validate_backup(bundle), exported)
        archived = ScheduleStore(bundle / backup.PUBLICATION_DATABASE).snapshot()
        self.assertEqual(archived, self.store.snapshot())
        self.assertEqual(contents(self.data), source)
        return archived

    def refuse(self, source):
        before = contents(source)
        destination = self.root / ("rejected-" + source.name)
        with self.assertRaises(backup.BackupError):
            backup.backup(source, destination)
        self.assertEqual(contents(source), before)
        self.assertFalse(destination.exists())

        # A previously exported inconsistent bundle can still have valid file hashes.
        archive = shutil.copytree(source, self.root / ("archive-" + source.name))
        files = backup._presence(archive)
        seal = backup._seal(archive, files, str(uuid4()), lambda: None)
        (archive / backup.COMPLETE).write_bytes(seal)
        sealed = contents(archive)
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(archive)
        self.assertEqual(contents(archive), sealed)

    def omit_roles(self, *participants):
        for participant in participants:
            with self.subTest(missing=participant):
                source = shutil.copytree(self.data, self.root / participant)
                roles = ConnectedRoleStore(source / backup.ROLE_DATABASE)

                def omit(value, participant=participant):
                    if participant != "group":
                        del value["computers"][participant]
                        return
                    # Keep the role store valid while orphaning only the occurrence's group.
                    previous = value["computers"]["creator"]["group"]
                    replacement = str(uuid4())
                    value["groups"][replacement] = value["groups"].pop(previous)
                    for row in value["computers"].values():
                        if row["group"] == previous:
                            row["group"] = replacement

                roles.change(roles.read()["revision"], omit, lambda: None)
                backup.connected_role_backup.snapshot(source)
                self.refuse(source)

    def test_mixed_physical_and_virtual_boards_and_rotations_require_all_participants(self):
        self.connect(mixed=True)
        self.virtual_notes(native=True, paired=True)
        self.ordinary(BOARD, LogicalMessage.blank(), "physical")
        self.ordinary(PHYSICAL_NOTE, NoteMessage.blank(), "physical_note")
        self.ordinary(self.virtual_flagship, rotation(LogicalMessage.blank()), ASSISTANT_ACTOR)
        self.ordinary(VIRTUAL_NOTE_PLAYBACK_TARGET_ID, rotation(NoteMessage.blank()), "rotation")
        ledger = self.verify()
        self.assertEqual(len(ledger["entries"]), 4)
        self.assertEqual(len(ledger["note_entries"]), 2)
        self.assertNotIn("ownership", ledger["note_entries"][0])
        self.omit_roles("physical", "physical_note", "rotation", "group", "creator", "authorizer")

    def test_connected_note_before_ordinary_handoff_requires_roles_and_both_settings(self):
        self.connect()
        self.virtual_notes(paired=True)
        ledger = self.verify()
        self.assertNotIn("connected", ledger)
        self.assertEqual(ledger["entries"], [])
        self.assertEqual(len(ledger["note_entries"]), 1)
        self.omit_roles("group", "creator", "authorizer")
        for missing in (
            ("roles.sqlite3", "roles.registered"),
            ("shared-settings",),
        ):
            with self.subTest(missing=missing):
                self.refuse(
                    shutil.copytree(
                        self.data, self.root / missing[0], ignore=shutil.ignore_patterns(*missing)
                    )
                )
        for table, database, sql, args in (
            ("settings", backup.shared_settings_backup.DATABASE, "DELETE FROM settings", ()),
            ("preferences", backup.PUBLICATION_DATABASE, "DELETE FROM preferences", ()),
            (
                "target_preferences",
                backup.PUBLICATION_DATABASE,
                "DELETE FROM target_preferences WHERE target_id=?",
                (VIRTUAL_NOTE_STARTUP_ENTRY_ID,),
            ),
        ):
            with self.subTest(missing=table):
                source = shutil.copytree(self.data, self.root / table)
                with closing(sqlite3.connect(source / database, autocommit=True)) as connection:
                    self.assertEqual(connection.execute(sql, args).rowcount, 1)
                self.refuse(source)

    def test_connected_controller_note_needs_settings_without_a_computer(self):
        self.connect()
        self.virtual_notes(controller=True)
        row = self.verify()["note_entries"][0]
        self.assertIsNone(row["ownership"]["creator"])
        self.refuse(
            shutil.copytree(
                self.data, self.root / "missing", ignore=shutil.ignore_patterns("shared-settings")
            )
        )

    def test_native_board_rotation_and_note_do_not_require_connected_settings(self):
        self.store.initialize()
        self.virtual_notes(native=True)
        for target, content in (
            ("native", LogicalMessage.blank()),
            (VIRTUAL_NOTE_PLAYBACK_TARGET_ID, rotation(NoteMessage.blank())),
        ):
            command = request(
                self.store.snapshot(),
                id=str(uuid4()),
                definition=definition(target=target) | {"message": encode(content)},
            )
            self.store.mutate(command, NOW, "UTC")
        ledger = self.verify()
        self.assertNotIn("connected", ledger)
        self.assertNotIn("ownership", ledger["note_entries"][0])
        self.assertFalse((self.data / "shared-settings").exists())
