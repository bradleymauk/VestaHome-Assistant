"""Unsupported-version samples without constructing retired schemas."""

import shutil
import sqlite3
from contextlib import closing


def seed_retired_library_header(source, destination, version):
    """Retag a disposable copy to exercise admission before schema reads."""
    destination.parent.mkdir()
    shutil.copyfile(source, destination)
    with closing(sqlite3.connect(destination)) as connection:
        connection.execute(f"PRAGMA user_version={version}")
