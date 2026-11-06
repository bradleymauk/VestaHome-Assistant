"""Private durable combined-save intent; executor-only, bounded and fail-closed."""

import json
import os
import stat
import tempfile
from pathlib import Path

from .board_settings_store import _pairs, _plain
from .domain.board_save import BoardSaveIntent
from .domain.board_settings import BoardSettingsError
from .library_database import _off_loop

MAX_BYTES = 1024 * 1024


class BoardSaveJournal:
    """Separate from v1 appearance storage; browsing never creates either directory."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / "journal.json"

    def load(self):
        _off_loop()
        try:
            for parent in self.directory.parents:
                _plain(parent, directory=True)
            try:
                _plain(self.directory, directory=True)
            except FileNotFoundError:
                return None
            # A missing file in an existing directory is damage, not first setup.
            _plain(self.path)
            descriptor = os.open(self.path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            with _owned_stream(descriptor, "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise BoardSettingsError("invalid_board_settings")
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise BoardSettingsError("invalid_board_settings")
            value = json.loads(raw, object_pairs_hook=_pairs)
            if (
                type(value) is not dict
                or set(value) != {"version", "pending"}
                or type(value["version"]) is not int
                or value["version"] not in (1, 2)
            ):
                raise BoardSettingsError("invalid_board_settings")
            has_actor = type(value["pending"]) is dict and "actor_id" in value["pending"]
            if (value["version"] == 2) != has_actor:
                raise BoardSettingsError("invalid_board_settings")
            return (
                None
                if value["pending"] is None
                else BoardSaveIntent.from_document(value["pending"])
            )
        except BoardSettingsError:
            raise
        except OSError, ValueError, UnicodeError, RecursionError:
            raise BoardSettingsError() from None

    def replace(self, expected, proposed):
        """Retain a cleared journal tombstone; never delete an uncertain intent."""
        _off_loop()
        if self.load() != expected:
            raise BoardSettingsError("stale_board_settings")
        if proposed is not None:
            proposed = BoardSaveIntent.from_document(proposed.document())
        payload = json.dumps(
            {
                "version": 2 if proposed is not None and proposed.actor_id is not None else 1,
                "pending": None if proposed is None else proposed.document(),
            },
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode()
        if len(payload) > MAX_BYTES:
            raise BoardSettingsError("board_settings_limit")
        temporary, created, replaced = None, False, False
        try:
            try:
                self.directory.mkdir(mode=0o700)
                created = True
            except FileExistsError:
                _plain(self.directory, directory=True)
            descriptor, temporary = tempfile.mkstemp(prefix=".pending-", dir=self.directory)
            with _owned_stream(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            temporary, replaced = None, True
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
                try:
                    self.directory.rmdir()
                except OSError:
                    pass


def _owned_stream(descriptor, mode):
    """Transfer descriptor ownership only after a stream is successfully created."""
    try:
        return os.fdopen(descriptor, mode)
    except BaseException:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise
