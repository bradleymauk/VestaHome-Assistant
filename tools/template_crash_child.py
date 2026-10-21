"""Abrupt exits restricted to the named disposable starter-test directory."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.template_store import TemplateStore  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def crash(*_args):
    os._exit(73)  # Deliberate process death: no Python rollback/finally.


def main():
    sys.addaudithook(deny_network)
    phase, directory = sys.argv[1], Path(sys.argv[2]).resolve()
    if not directory.is_dir() or not directory.name.startswith("vestahome-starters-"):
        raise ValueError("Disposable starter fixture required")
    store = TemplateStore(directory / "templates.sqlite3")
    if phase == "initialize":
        store._before_commit = crash
        store.initialize()
    elif phase in ("before", "after"):
        if phase == "before":

            def spill(connection):
                connection.execute("PRAGMA cache_size=1")
                connection.execute("UPDATE states SET hidden=hidden")
                crash()

            store._before_commit = spill
        else:
            store._after_commit = crash
        store.mutate(**json.loads(sys.stdin.read(8192)))
    raise AssertionError("Crash phase not reached")


if __name__ == "__main__":
    main()
