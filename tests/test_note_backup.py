"""Offline operator backup for the Home Assistant Note Store."""

import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from custom_components.vestahome.content_admin import main
from custom_components.vestahome.note_playground import STORAGE_KEY, NotePlayground
from tests.test_note_playground import ACTOR, MemoryStore, SocketFreeTestLoop, frame_with


class NoteBackupTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = SocketFreeTestLoop

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.root = Path(directory)
        self.source = self.root / STORAGE_KEY
        self.bundle = self.root / "note-backup.json"
        self.staged = self.root / "staged-note.json"

    def command(self, action, source, destination, *, stopped=True):
        args = [action, "--source", str(source), "--destination", str(destination)]
        if stopped:
            args.extend(("--host-stopped", "--clients-closed"))
        with redirect_stdout(StringIO()) as output:
            status = main(args)
        return status, json.loads(output.getvalue())

    def write_store(self, data):
        self.source.write_text(
            json.dumps({"version": 1, "minor_version": 1, "key": STORAGE_KEY, "data": data}),
            encoding="utf-8",
        )

    async def test_backup_and_staging_preserve_frame_preferences_and_receipt_and_pause_active(self):
        store = MemoryStore()
        note = NotePlayground(store)
        collection, operation = str(uuid4()), str(uuid4())
        frame = frame_with("Heart")

        async def allowed():
            pass

        published = await note.publication(
            {
                "op": "publish_execute",
                "collection": collection,
                "operation": operation,
                "revision": 0,
                "frame": frame,
            },
            ACTOR,
            allowed,
        )
        favorite = await note.set_preferences(published["revision"], favorite=True)
        profile = {"appearance": "White", "area_id": "office"}
        profiled = await note.set_preferences(favorite["revision"], profile=profile)
        self.assertTrue(profiled["committed"])
        due = "2026-12-01T12:01"
        await note.change_schedule(
            (await note.schedules())["revision"],
            "create",
            datetime(2026, 12, 1, 12, tzinfo=UTC),
            local=due,
            repeat="once",
            timezone="UTC",
            proposed=frame_with("Red"),
        )
        self.write_store(store.data)
        original_bytes = self.source.read_bytes()
        self.assertEqual(
            self.command("backup-note", self.source, self.bundle, stopped=False)[1]["error"],
            "content_maintenance_stop_required",
        )
        self.assertFalse(self.bundle.exists())
        self.assertEqual(self.command("backup-note", self.source, self.bundle)[0], 0)
        self.assertEqual(
            self.command("restore-note", self.bundle, self.staged),
            (0, {"ok": True, "result": "note_restore_staged", "newly_paused": 1}),
        )
        self.assertEqual(self.source.read_bytes(), original_bytes)
        restored_store = MemoryStore()
        restored_store.data = json.loads(self.staged.read_bytes())["data"]
        restored = NotePlayground(restored_store)
        snapshot = await restored.snapshot()
        self.assertTrue(snapshot["visible"] and snapshot["favorite"])
        self.assertEqual(snapshot["profile"], profile)
        now = datetime(2026, 12, 1, 12, 1, tzinfo=UTC)
        await restored.dispatch_schedules(now, started=now)
        self.assertEqual(await restored.snapshot(), snapshot)
        self.assertEqual((await restored.schedules())["entries"][0]["state"], "paused")
        receipt = await restored.publication(
            {"op": "publish_original", "collection": collection, "operation": operation},
            ACTOR,
            allowed,
        )
        self.assertEqual(receipt["frame"], published["frame"])
        self.assertEqual(receipt["receipt"], published["receipt"])
        self.assertEqual(receipt["profile"], profile)
        staged_bytes = self.staged.read_bytes()
        self.assertEqual(self.command("restore-note", self.bundle, self.staged)[0], 2)
        self.assertEqual(self.staged.read_bytes(), staged_bytes)

    def test_corrupt_or_foreign_snapshot_does_not_create_destination(self):
        data = {"revision": 0, "frame": frame_with("A").to_data()}
        self.write_store(data | {"unexpected": True})
        self.assertEqual(self.command("backup-note", self.source, self.bundle)[0], 2)
        self.assertFalse(self.bundle.exists())
        self.write_store(data)
        self.assertEqual(self.command("backup-note", self.source, self.bundle)[0], 0)
        bundle = json.loads(self.bundle.read_bytes())
        bundle["store"]["data"]["frame"] = frame_with("Red").to_data()
        self.bundle.write_text(json.dumps(bundle), encoding="utf-8")
        self.assertEqual(self.command("restore-note", self.bundle, self.staged)[0], 2)
        self.assertFalse(self.staged.exists())

    def test_abrupt_exit_leaves_only_incomplete_work_and_retry_publishes(self):
        self.write_store({"revision": 0, "frame": frame_with("Heart").to_data()})
        environment = {
            key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
        }
        for action, source, destination in (
            ("backup-note", self.source, self.bundle),
            ("restore-note", self.bundle, self.staged),
        ):
            with self.subTest(action=action):
                original = source.read_bytes()
                result = subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        "-B",
                        "-W",
                        "error",
                        "-c",
                        """
import os
import sys
sys.path.insert(0, sys.argv.pop(1))
from custom_components.vestahome import note_backup
from custom_components.vestahome.content_admin import main
write = note_backup._write
def interrupt(path, data):
    write(path, data[:len(data) // 2])
    os._exit(73)
note_backup._write = interrupt
raise SystemExit(main(sys.argv[1:]))
""",
                        str(Path(__file__).resolve().parents[1]),
                        action,
                        "--source",
                        str(source),
                        "--destination",
                        str(destination),
                        "--host-stopped",
                        "--clients-closed",
                    ],
                    env=environment,
                    capture_output=True,
                    timeout=15,
                    check=False,
                )
                self.assertEqual((result.returncode, result.stdout, result.stderr), (73, b"", b""))
                self.assertFalse(destination.exists())
                self.assertEqual(source.read_bytes(), original)
                self.assertEqual(self.command(action, source, destination)[0], 0)
        self.assertEqual(len(list(self.root.glob(".note-incomplete-*"))), 2)
