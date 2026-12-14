"""Interrupt schema-17 Library operations in a disposable fixture process."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import connected_library_schema, library_database  # noqa: E402
from custom_components.vestahome.attribution_store import AttributionStore  # noqa: E402
from custom_components.vestahome.connected_library_authority import (  # noqa: E402
    ConnectedAuthority,
    ServerActor,
)
from custom_components.vestahome.connected_library_wire import dispatch  # noqa: E402
from custom_components.vestahome.connected_role_store import ConnectedRoleStore  # noqa: E402
from custom_components.vestahome.library_catalog_records import CatalogRecords  # noqa: E402
from custom_components.vestahome.library_installation import InstallationRepository  # noqa: E402
from custom_components.vestahome.library_records import LibraryRecords  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def crash(*_args):
    os._exit(73)


class Fence:
    def claim(self):
        pass


def main():
    sys.addaudithook(deny_network)
    phase, path = sys.argv[1], Path(sys.argv[2]).resolve()
    if path.name != "library.sqlite3" or not path.parent.parent.name.startswith(
        "vestahome-connected-library-crash-"
    ):
        raise ValueError("Disposable connected Library fixture required")
    installation = InstallationRepository(path)
    if phase.startswith("initialize-"):
        if phase == "initialize-before":
            initialize = connected_library_schema.initialize

            def interrupt(*args):
                initialize(*args)
                crash()

            connected_library_schema.initialize = interrupt
        elif phase == "initialize-after":
            create = installation.database._create

            def interrupt(*args, **kwargs):
                create(*args, **kwargs)
                crash()

            installation.database._create = interrupt
        else:
            raise ValueError("Unknown initialization phase")
        installation.validate_startup()
        raise AssertionError("Crash phase not reached")

    installation.validate_startup()
    repository = installation.repository
    if phase == "backup":
        clock = library_database.time.monotonic
        calls = 0

        def monotonic():
            nonlocal calls
            calls += 1
            if calls == 2:
                crash()
            return clock()

        library_database.time = SimpleNamespace(monotonic=monotonic)
        repository.backup(path.with_name("interrupted.sqlite3"))
        raise AssertionError("Crash phase not reached")

    open_connection = repository.database._connect

    def connect(*, readonly):
        connection = open_connection(readonly=readonly)
        if not readonly:
            connection.execute("PRAGMA cache_size=1")
        return connection

    repository.database._connect = connect
    boundary = phase.removeprefix("merge-").removeprefix("attribution-")
    if boundary in ("before", "after"):
        setattr(repository, "_before_commit" if boundary == "before" else "_after_commit", crash)
    else:
        records, method = {
            "archive": (LibraryRecords, "write_item"),
            "category-delete": (CatalogRecords, "retire_category"),
            "category-restore": (LibraryRecords, "activate_category"),
        }[phase]
        action = getattr(records, method)

        def interrupt(*args, **kwargs):
            action(*args, **kwargs)
            crash()

        setattr(records, method, interrupt)

    if phase in ("merge-before", "merge-after"):
        import json

        from tests.owned_merge_backup_fixture import exchange

        exchange(repository, json.loads(sys.stdin.read(16384)))
        raise AssertionError("Merge crash phase not reached")

    authority = ConnectedAuthority(ConnectedRoleStore(path.with_name("roles.sqlite3")))
    actor = ServerActor(None, "crash-admin", "crash-browser", True)
    audit = (
        AttributionStore(path.with_name("action-attribution.sqlite3"))
        if phase.startswith("attribution-")
        else None
    )
    dispatch(repository, authority, actor, sys.stdin.read(16384), Fence(), audit)
    raise AssertionError("Crash phase not reached")


if __name__ == "__main__":
    main()
