"""Abrupt-exit probes restricted to owned synthetic History test directories."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import library_playground  # noqa: E402
from custom_components.vestahome.domain.history import HistoryRecord, HistorySummary  # noqa: E402
from custom_components.vestahome.domain.message import LogicalMessage  # noqa: E402
from custom_components.vestahome.history_installation import HistoryInstallation  # noqa: E402
from custom_components.vestahome.history_publication import publish_playground  # noqa: E402
from custom_components.vestahome.library_installation import InstallationRepository  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def crash(*_args):
    os._exit(73)


def main():
    sys.addaudithook(deny_network)
    phase, directory = sys.argv[1:]
    directory = Path(directory).resolve()
    if not directory.is_dir() or not directory.name.startswith("vestahome-history-crash-"):
        raise ValueError("Disposable History fixture required")
    installation = HistoryInstallation(directory / "history.sqlite3")
    if phase.startswith("initialize-"):
        seams = {
            "initialize-reserve": "_before_initialize",
            "initialize-database": "_before_registration",
            "initialize-complete": "_after_registration",
        }
        setattr(installation, seams[phase], crash)
        installation.initialize()
        raise AssertionError("Crash phase not reached")
    installation.validate_startup()
    history = installation.repository
    library = InstallationRepository(directory / "library.sqlite3")
    library.validate_startup()
    original_connect = history._connect

    def connect(*, readonly):
        connection = original_connect(readonly=readonly)
        if not readonly:
            connection.execute("PRAGMA cache_size=1")
        return connection

    history._connect = connect
    if phase in ("delete-before", "delete-after", "upgrade-before", "upgrade-after"):
        setattr(history, "_before_commit" if phase.endswith("before") else "_after_commit", crash)
        state, summaries = history.list_metadata()
        if phase.startswith("delete"):
            history.delete(
                state.store_id,
                state.revision,
                "00000000-0000-0000-0000-000000000998",
                (summaries[0].identity,),
            )
        else:
            history.upgrade(state.store_id, state.revision)
        raise AssertionError("Crash phase not reached")
    original_publish = library_playground.publish

    def publish(records, *args):
        records.connection.execute("PRAGMA publication_library.cache_size=1")
        result = original_publish(records, *args)
        # Pressure the tiny attached cache after its Current update.
        records.connection.execute("SELECT sql FROM publication_library.sqlite_master").fetchall()
        if phase == "current":
            crash()
        return result

    library_playground.publish = publish
    if phase == "history":
        original_append = history._append_record

        def append(*args):
            original_append(*args)
            crash()

        history._append_record = append
    elif phase == "before":
        history._before_commit = crash
    elif phase == "after":
        history._after_commit = crash
    elif phase != "current":
        raise ValueError("Unknown synthetic phase")
    record = HistoryRecord(
        HistorySummary(
            "00000000-0000-0000-0000-000000000999",
            "synthetic",
            "Synthetic Playground",
            "playground",
            "2026-10-18T12:00:00Z",
        ),
        LogicalMessage([["Heart"] * 22 for _ in range(6)]),
    )
    publish_playground(history, library.repository, record, 0, 30)
    raise AssertionError("Crash phase not reached")


if __name__ == "__main__":
    main()
