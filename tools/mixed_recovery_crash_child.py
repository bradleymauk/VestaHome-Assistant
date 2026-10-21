"""Abrupt mixed transaction exit, restricted to the owned synthetic fixture."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.library_catalog_repository import CatalogRepository  # noqa: E402
from custom_components.vestahome.library_receipts import OperationToken  # noqa: E402
from custom_components.vestahome.library_template_recovery import MixedRecovery  # noqa: E402
from custom_components.vestahome.template_store import TemplateStore  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def crash(*_args):
    os._exit(73)  # No Python rollback/finally: the parent must admit native recovery.


def main():
    sys.addaudithook(deny_network)
    phase, root = sys.argv[1], Path(sys.argv[2]).resolve()
    if not root.is_dir() or not root.name.startswith("vestahome-catalog-probe-"):
        raise ValueError("Disposable mixed recovery fixture required")
    text = (ROOT / "custom_components/vestahome/graphic-catalog-v1.json").read_text(
        encoding="utf-8"
    )
    library = CatalogRepository(root / "catalog1.sqlite3", text)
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
    MixedRecovery(library, TemplateStore(root / "templates.sqlite3")).execute(
        OperationToken(**request["token"]), **request["request"]
    )
    raise AssertionError("Crash phase not reached")


if __name__ == "__main__":
    main()
