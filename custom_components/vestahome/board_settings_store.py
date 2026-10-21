"""Strict private atomic metadata document; all methods run off the event loop."""

import json
import os
import stat
import tempfile
from pathlib import Path

from .domain.board_settings import BoardSettings, BoardSettingsError
from .library_database import _off_loop

MAX_BYTES = 256 * 1024


def _plain(path, directory=False):
    metadata = path.lstat()
    if getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or not (
        stat.S_ISDIR(metadata.st_mode) if directory else stat.S_ISREG(metadata.st_mode)
    ):
        raise BoardSettingsError("invalid_board_settings")


def _pairs(values):
    result = {}
    for key, value in values:
        if key in result:
            raise BoardSettingsError("invalid_board_settings")
        result[key] = value
    return result


class BoardSettingsStore:
    """No implicit repair, migration, reset, content backup or credential access."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / "settings.json"

    def load(self):
        _off_loop()
        try:
            for parent in self.directory.parents:
                _plain(parent, directory=True)
            try:
                _plain(self.directory, directory=True)
            except FileNotFoundError:
                return BoardSettings()
            _plain(self.path)
            descriptor = os.open(self.path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            with os.fdopen(descriptor, "rb") as stream:
                metadata = os.fstat(stream.fileno())
                if not stat.S_ISREG(metadata.st_mode):
                    raise BoardSettingsError("invalid_board_settings")
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise BoardSettingsError("invalid_board_settings")
            return BoardSettings.from_document(json.loads(raw, object_pairs_hook=_pairs))
        except BoardSettingsError:
            raise
        except OSError, ValueError, UnicodeError:
            raise BoardSettingsError() from None

    def save(self, expected, proposed):
        _off_loop()
        if self.load() != expected:
            raise BoardSettingsError("stale_board_settings")
        if proposed == expected:
            return expected
        payload = json.dumps(proposed.document(), ensure_ascii=True, separators=(",", ":")).encode()
        if len(payload) > MAX_BYTES:
            raise BoardSettingsError("board_settings_limit")
        temporary = None
        created = False
        replaced = False
        try:
            try:
                self.directory.mkdir(mode=0o700)
                created = True
            except FileExistsError:
                _plain(self.directory, directory=True)
            descriptor, temporary = tempfile.mkstemp(prefix=".pending-", dir=self.directory)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            replaced = True
            temporary = None
            if os.name != "nt":
                descriptor = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
            return proposed
        except OSError:
            raise BoardSettingsError() from None
        finally:
            if temporary is not None:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass
            if created and not replaced:
                # Roll back only our exclusively created, still-empty directory.
                # Existing directories and uncertain completed replacements remain.
                try:
                    self.directory.rmdir()
                except OSError:
                    pass
