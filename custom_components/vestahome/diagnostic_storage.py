"""Read-only schema metadata and aggregate counts for VestaHome stores."""

import sqlite3
import stat
from contextlib import closing
from datetime import UTC, datetime
from time import monotonic

from .attribution_store import APPLICATION_ID as ATTRIBUTION_ID
from .attribution_store import LIMIT
from .attribution_store import SCHEMA_VERSION as ATTRIBUTION_VERSION
from .connected_role_rows import APPLICATION_ID as ROLE_ID
from .content_backup import CONTENT_STORES
from .history_repository import APPLICATION_ID as PUBLICATION_ID
from .library_database import APPLICATION_ID as LIBRARY_ID
from .library_database import _off_loop
from .shared_settings_store import APPLICATION as SETTINGS_ID

_IDENTITIES = {
    "library": LIBRARY_ID,
    "publication": PUBLICATION_ID,
    "attribution": ATTRIBUTION_ID,
    "settings": SETTINGS_ID,
    "roles": ROLE_ID,
}


def _size(path):
    try:
        info = path.lstat()
        return info.st_size if stat.S_ISREG(info.st_mode) else None
    except FileNotFoundError:
        return "missing"
    except OSError:
        return None


def _inspect(path, application_id, query=None, *, required_version=None):
    installed = None
    try:
        with closing(
            sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.05, autocommit=True)
        ) as connection:
            deadline = monotonic() + 0.05
            connection.set_progress_handler(lambda: monotonic() >= deadline, 1000)
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("BEGIN")
            if connection.execute("PRAGMA application_id").fetchone() != (application_id,):
                return None, None
            installed = connection.execute("PRAGMA user_version").fetchone()[0]
            if not query or required_version is not None and installed != required_version:
                return installed, None
            return installed, connection.execute(query).fetchone()
    except sqlite3.Error, OSError:
        return installed, None


def snapshot(database, attribution):
    """Collect aggregate bytes/counts without opening private row payloads."""
    _off_loop()
    directory = database._path.parent
    stores, versions, counts = {}, {}, {}
    queries = {
        "library": """SELECT
        (SELECT count(*) FROM items WHERE trashed=0),
        (SELECT count(*) FROM items WHERE trashed=1),
        (SELECT count(*) FROM rotations WHERE deleted=0),
        (SELECT count(*) FROM rotations WHERE deleted=1)""",
        "attribution": "SELECT count(*) FROM actions" if attribution is not None else None,
    }
    # Read the installed version and counts in the same transaction. An absent
    # store consumes no space but is distinct from a real schema version zero.
    # Live owners can place their stores outside the default backup layout.
    paths = {"library": database._path}
    if attribution is not None:
        paths["attribution"] = attribution.path
    for name, relative in CONTENT_STORES.items():
        path = paths.get(name, directory / relative)
        size = _size(path)
        stores[name] = 0 if size == "missing" else size
        if size is None or size == "missing":
            versions[name] = size
            continue
        versions[name], counts[name] = _inspect(
            path,
            _IDENTITIES[name],
            queries.get(name),
            required_version=ATTRIBUTION_VERSION if name == "attribution" else None,
        )
    records, used = counts.get("library"), counts.get("attribution")
    return {
        "captured_at": datetime.now(UTC).isoformat(),
        "stores": stores,
        "versions": versions,
        "total_bytes": None if None in stores.values() else sum(stores.values()),
        "boards": records[:2] if records is not None else None,
        "rotations": records[2:] if records is not None else None,
        "attribution": {"used": used[0] if used else None, "limit": LIMIT},
    }
