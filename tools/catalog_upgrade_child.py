"""Abrupt-exit catalog maintenance fixture restricted to an owned temporary store."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import library_catalog_upgrade as upgrade  # noqa: E402
from custom_components.vestahome.library_database import LibraryDatabase  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def main():
    sys.addaudithook(deny_network)
    path, target, phase = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    if (
        not path.is_absolute()
        or path.parent != target.parent
        or not path.parent.name.startswith("vestahome-catalog-probe-")
        or not path.name.startswith("catalog")
        or target.name != "before-upgrade.sqlite3"
        or phase
        not in {
            "backup_verified",
            "upgrade_ddl",
            "upgrade_before_commit",
            "upgrade_after_commit",
            "rollback_ddl",
            "rollback_before_commit",
            "rollback_after_commit",
            "wal",
        }
    ):
        raise ValueError("Disposable catalog maintenance fixture required")
    if phase == "wal":
        connection = LibraryDatabase(path)._connect(readonly=False)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("UPDATE collection SET generation=generation+1")
        os._exit(73)
    request = json.loads(sys.stdin.read())
    original_connect = LibraryDatabase._connect

    def connect(database, *, readonly):
        connection = original_connect(database, readonly=readonly)
        if not readonly:
            connection.execute("PRAGMA cache_size=1")
        return connection

    def crash(name):
        if name == phase:
            os._exit(73)

    LibraryDatabase._connect = connect
    upgrade._phase = crash
    upgrade.maintain_catalog(path, target, **request)
    raise AssertionError("Abrupt-exit phase was not reached")


if __name__ == "__main__":
    main()
