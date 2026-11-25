"""Synthetic child for failure-isolation qualification; never a runtime service."""

import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "artifacts/ha-frontend-tests"
MARKER = ".vestahome-disposable-worker"


def disposable_database(value):
    path = Path(value)
    if (
        not path.is_absolute()
        or path.is_symlink()
        or not path.resolve(strict=True).is_relative_to(ROOT.resolve())
        or path.name != "claims.sqlite3"
    ):
        raise ValueError("Only an owned disposable worker database is allowed.")
    marker = path.parent / MARKER
    if (
        marker.is_symlink()
        or not marker.is_file()
        or marker.stat().st_size != 14
        or marker.read_bytes() != b"synthetic-only"
    ):
        raise ValueError("Disposable worker marker is required.")
    return path


def deny_network(event, _arguments):
    if event.startswith("socket."):
        raise PermissionError("Worker qualification never contacts a network.")


def run(value, fault):
    path = disposable_database(value)
    if fault not in {"non_yielding", "hung_store", "before_admission", "after_claim"}:
        raise ValueError("Unknown synthetic worker fault.")
    if fault == "before_admission":
        os._exit(17)
    if fault == "non_yielding":
        print("waiting", flush=True)
        while True:
            pass
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=30)) as connection:
        if fault == "hung_store":
            print("waiting", flush=True)
            connection.execute("BEGIN IMMEDIATE")
            raise AssertionError("The synthetic store lock unexpectedly released.")
        row = connection.execute("SELECT state FROM claims WHERE id=1").fetchone()
        if row is not None:
            if row != ("uncertain",):
                raise AssertionError("Unknown synthetic original outcome.")
            print("original:uncertain", flush=True)
            return
        connection.execute("INSERT INTO claims VALUES(1,'uncertain')")
        connection.commit()
    os._exit(18)


if __name__ == "__main__":
    sys.addaudithook(deny_network)
    if len(sys.argv) != 3:
        raise ValueError("Require one disposable database and a synthetic fault.")
    run(*sys.argv[1:])
