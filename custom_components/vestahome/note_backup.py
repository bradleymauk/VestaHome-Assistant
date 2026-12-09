"""Offline backup and non-overwriting restore staging for the HA Note Store."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .content_backup import BackupError, _encode, _path, _safe, _small, _sync, _write
from .domain.message import _reject_constant, _unique_object
from .domain.scheduling import pause_active
from .note_playground import NOTE_STORAGE_FIELDS, STORAGE_KEY, NotePlayground

MAX_STORE_BYTES = 2_000_000
FORMAT = "vestahome.note-backup-v1"


def _read(path, limit):
    return json.loads(
        _small(path, limit).decode("utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_constant,
    )


def _validate_store(value):
    if (
        type(value) is not dict
        or set(value) != {"version", "minor_version", "key", "data"}
        or type(value["version"]) is not int
        or value["version"] != 1
        or type(value["minor_version"]) is not int
        or value["minor_version"] != 1
        or value["key"] != STORAGE_KEY
        or type(value["data"]) is not dict
        or value["data"].keys() - NOTE_STORAGE_FIELDS
    ):
        raise BackupError("invalid_note_backup")
    return NotePlayground.validate_storage(value["data"])


def _read_backup(path):
    value = _read(path, MAX_STORE_BYTES * 2)
    if (
        type(value) is not dict
        or set(value) != {"format", "store", "sha256"}
        or value["format"] != FORMAT
        or value["sha256"] != hashlib.sha256(_encode(value["store"])).hexdigest()
    ):
        raise BackupError("invalid_note_backup")
    _validate_store(value["store"])
    return value["store"]


def _write_new(path, value, verify):
    with TemporaryDirectory(prefix=".note-incomplete-", dir=path.parent) as directory:
        staged = Path(directory) / "note.json"
        _write(staged, _encode(value))
        if not verify(staged):
            raise BackupError("invalid_note_backup")
        # Windows rename refuses replacement. POSIX rename would overwrite the
        # destination, so use a hard link to publish without replacement there.
        try:
            if os.name == "nt":
                os.rename(staged, path)
            else:
                os.link(staged, path)
        except FileExistsError:
            raise BackupError("note_backup_destination_exists") from None
    _sync(path.parent)


def backup_note(source, destination):
    """Seal one stopped HA Note Store, excluding configuration and credentials."""
    source, destination = _path(source), _path(destination)

    def backup():
        value = _read(source, MAX_STORE_BYTES)
        _validate_store(value)
        _write_new(
            destination,
            {
                "format": FORMAT,
                "store": value,
                "sha256": hashlib.sha256(_encode(value)).hexdigest(),
            },
            lambda staged: _read_backup(staged) == value,
        )

    return _safe(backup)


def restore_note(source, destination):
    """Stage an HA Store in an empty destination path and pause automatic work."""
    source, destination = _path(source), _path(destination)

    def restore():
        value = _read_backup(source)
        _, revision, _, _, rows = _validate_store(value)
        active = sum(row["state"] == "active" for row in rows)
        if active:
            value["data"]["schedule_revision"] = NotePlayground.schedule_revision(value["data"]) + 1
            value["data"]["revision"] = revision + 1
            value["data"]["schedules"] = pause_active(rows, lambda _row: True)
        _validate_store(value)
        _write_new(destination, value, lambda staged: _read(staged, MAX_STORE_BYTES * 2) == value)
        return active

    return _safe(restore)
