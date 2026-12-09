"""Content backup link/reparse refusal with synthetic metadata, no special privileges."""

import stat
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from custom_components.vestahome import content_backup as backup


class ContentPathTests(unittest.TestCase):
    def test_regular_child_admission_rejects_reparse_attributes_and_nonregular_modes(self):
        for mode, attributes, admitted in (
            (stat.S_IFREG, 0, True),
            (stat.S_IFREG, None, True),
            (stat.S_IFREG, 0x20, True),
            (stat.S_IFREG, 0x400, False),
            (stat.S_IFREG, 0x420, False),
            (stat.S_IFLNK, 0, False),
            (stat.S_IFDIR, 0, False),
        ):
            with self.subTest(mode=mode, attributes=attributes):
                info = SimpleNamespace(st_mode=mode, st_file_attributes=attributes)
                if attributes is None:
                    del info.st_file_attributes
                child = SimpleNamespace(lstat=lambda info=info: info)
                if admitted:
                    backup._regular(child)
                else:
                    with self.assertRaisesRegex(backup.BackupError, "invalid_content_backup"):
                        backup._regular(child)

    def test_manifest_and_restore_markers_refuse_reparse_before_reading(self):
        for name in (backup.COMPLETE, backup.PENDING, backup.ACTIVATED):
            with self.subTest(name=name):
                info = SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400)
                child = SimpleNamespace(
                    lstat=lambda info=info: info,
                    open=Mock(side_effect=AssertionError("Reparse payload opened")),
                )
                with self.assertRaisesRegex(backup.BackupError, "invalid_content_backup"):
                    backup._small(child, 4096)
                child.open.assert_not_called()

    def test_reparse_store_is_refused_before_sqlite_admission_or_output_creation(self):
        with TemporaryDirectory(prefix="vestahome-content-path-") as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            child = source / "library.sqlite3"
            child.write_bytes(b"Synthetic placeholder, never a database")
            output = root / "backup"
            original = Path.lstat

            def lstat(path):
                info = original(path)
                if path == child:
                    return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
                return info

            with patch.object(Path, "lstat", new=lstat), patch.object(backup, "_admit") as admit:
                with self.assertRaisesRegex(backup.BackupError, "invalid_content_backup"):
                    backup.backup(source, output)
            admit.assert_not_called()
            self.assertFalse(output.exists())
            self.assertEqual(child.read_bytes(), b"Synthetic placeholder, never a database")

    def test_every_participating_store_registration_and_schedule_hold_refuses_reparse(self):
        with TemporaryDirectory(prefix="vestahome-content-presence-") as directory:
            root = Path(directory)
            names = (*backup.BACKUP_DATABASES, *backup.MARKERS.values(), backup.RESTORE_HOLD)
            for name in names:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(b"Synthetic metadata only")
            original = Path.lstat
            for name in names:
                with self.subTest(name=name):
                    target = root / name

                    def lstat(path, target=target):
                        info = original(path)
                        if path == target:
                            return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
                        return info

                    with patch.object(Path, "lstat", new=lstat):
                        with self.assertRaisesRegex(backup.BackupError, "invalid_content_backup"):
                            backup._presence(root)

    def test_digest_refuses_reparse_before_opening_payload_or_hashing(self):
        child = SimpleNamespace(
            lstat=lambda: SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400),
            open=Mock(side_effect=AssertionError("Payload opened")),
        )
        check = Mock()
        with self.assertRaisesRegex(backup.BackupError, "invalid_content_backup"):
            backup._digest(child, check)
        child.open.assert_not_called()
        check.assert_not_called()
