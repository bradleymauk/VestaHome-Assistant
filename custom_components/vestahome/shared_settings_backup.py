"""Reserved settings participant in the coherent content snapshot, never secrets."""

import sqlite3
from contextlib import closing

from .domain.shared_settings import SharedSettings, SharedSettingsError
from .shared_settings_store import FILENAME, MARKER, SharedSettingsStore

DIRECTORY = "shared-settings"
DATABASE = f"{DIRECTORY}/{FILENAME}"
REGISTRATION = f"{DIRECTORY}/{MARKER}"


def presence(directory, plain, regular):
    """Refuse partial, misplaced, linked or extra participants before copying."""
    for name in (FILENAME, MARKER):
        if (directory / name).exists() or (directory / name).is_symlink():
            raise SharedSettingsError("shared_settings_unavailable")
    root = directory / DIRECTORY
    if not root.exists() and not root.is_symlink():
        return ()
    plain(root, directory=True)
    if {row.name for row in root.iterdir()} != {FILENAME, MARKER}:
        raise SharedSettingsError("shared_settings_unavailable")
    for name in (FILENAME, MARKER):
        regular(root / name)
    return DATABASE, REGISTRATION


def snapshot(directory, collection):
    """Resolve stored context only for validation; it never establishes authority."""
    path = directory / DATABASE
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.25)) as reader:
        reader.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 3 * 65536)
        reader.execute("PRAGMA trusted_schema=OFF")
        reader.execute("PRAGMA query_only=ON")
        row = reader.execute("SELECT payload FROM settings WHERE singleton=1").fetchone()
        if row is None:
            raise SharedSettingsError("shared_settings_unavailable")
        current = SharedSettings(row[0])
    if current.context[2] != collection:
        raise SharedSettingsError("shared_settings_context_changed")
    return SharedSettingsStore(directory / DIRECTORY, current.context).snapshot()
