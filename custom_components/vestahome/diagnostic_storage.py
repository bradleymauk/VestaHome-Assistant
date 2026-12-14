"""Bounded, counts-only snapshot of databases owned by VestaHome."""

import sqlite3
import stat
from contextlib import closing
from datetime import UTC, datetime
from time import monotonic

from .attribution_store import APPLICATION_ID as ATTRIBUTION_ID
from .attribution_store import LIMIT
from .attribution_store import SCHEMA_VERSION as ATTRIBUTION_VERSION
from .content_backup import ATTRIBUTION_DATABASE, DATABASES
from .library_database import APPLICATION_ID as LIBRARY_ID
from .library_database import _off_loop
from .shared_settings_backup import DATABASE as SETTINGS_DATABASE

_STORES = (
    *zip(("library", "history", "templates", "schedules"), DATABASES, strict=True),
    ("attribution", ATTRIBUTION_DATABASE),
    ("settings", SETTINGS_DATABASE),
)


def _size(path):
    try:
        info = path.lstat()
        return info.st_size if stat.S_ISREG(info.st_mode) else None
    except FileNotFoundError:
        return 0
    except OSError:
        return None


def _counts(path, application_id, query, *, version=None):
    try:
        with closing(
            sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.05, autocommit=True)
        ) as connection:
            deadline = monotonic() + 0.05
            connection.set_progress_handler(lambda: monotonic() >= deadline, 1000)
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("BEGIN")
            if connection.execute("PRAGMA application_id").fetchone() != (application_id,):
                return None
            if version is not None and connection.execute("PRAGMA user_version").fetchone() != (
                version,
            ):
                return None
            return connection.execute(query).fetchone()
    except sqlite3.Error, OSError:
        return None


def snapshot(database, attribution):
    """Collect aggregate bytes/counts without opening private row payloads."""
    _off_loop()
    directory = database._path.parent
    stores = {name: _size(directory / relative) for name, relative in _STORES}
    # A missing database consumes zero disk space. Its unavailable record count
    # stays distinct from a verified count of zero.
    records = _counts(
        database._path,
        LIBRARY_ID,
        """SELECT
        (SELECT count(*) FROM items WHERE trashed=0),
        (SELECT count(*) FROM items WHERE trashed=1),
        (SELECT count(*) FROM rotations WHERE deleted=0),
        (SELECT count(*) FROM rotations WHERE deleted=1)""",
    )
    used = (
        _counts(
            attribution.path,
            ATTRIBUTION_ID,
            "SELECT count(*) FROM actions",
            version=ATTRIBUTION_VERSION,
        )
        if attribution is not None
        else None
    )
    return {
        "captured_at": datetime.now(UTC).isoformat(),
        "stores": stores,
        "total_bytes": None if None in stores.values() else sum(stores.values()),
        "boards": records[:2] if records is not None else None,
        "rotations": records[2:] if records is not None else None,
        "attribution": {"used": used[0] if used else None, "limit": LIMIT},
    }
