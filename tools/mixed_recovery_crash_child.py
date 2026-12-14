"""Abrupt mixed transaction exit, restricted to the owned synthetic fixture."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.connected_library_authority import (  # noqa: E402
    ConnectedAuthority,
    ServerActor,
)
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository  # noqa: E402
from custom_components.vestahome.connected_mixed_recovery import dispatch  # noqa: E402
from custom_components.vestahome.connected_role_store import ConnectedRoleStore  # noqa: E402
from custom_components.vestahome.template_store import TemplateStore  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def crash(*_args):
    os._exit(73)  # No Python rollback/finally: the parent must admit native recovery.


def main():
    sys.addaudithook(deny_network)
    phase, root = sys.argv[1], Path(sys.argv[2]).resolve()
    if not root.is_dir() or not root.name.startswith("vestahome-connected-mixed-"):
        raise ValueError("Disposable mixed recovery fixture required")
    text = (ROOT / "contracts/spec/graphic-catalog-v1.json").read_text(encoding="utf-8")
    library = ConnectedLibraryRepository(root / "library.sqlite3", text)
    library.validate_startup()
    roles = ConnectedAuthority(ConnectedRoleStore(root / "roles.sqlite3"))
    actor = ServerActor(None, "ha_admin", "ha_browser", True)
    if phase == "before":

        def spill(connection):
            for schema, table, column in (
                ("main", "items", "revision"),
                ("recovery_templates", "states", "revision"),
            ):
                connection.execute(f"PRAGMA {schema}.cache_size=1")
                connection.execute(f"UPDATE {schema}.{table} SET {column}={column}")
            crash()

        library._before_commit = spill
    elif phase == "after":
        library._after_commit = crash
    else:
        raise ValueError("Unknown fixture phase")
    request = json.loads(sys.stdin.read(65536))
    dispatch(
        library, TemplateStore(root / "templates.sqlite3"), roles, actor, request, lambda: None
    )
    raise AssertionError("Crash phase not reached")


if __name__ == "__main__":
    main()
