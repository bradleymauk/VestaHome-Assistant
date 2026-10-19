"""Abrupt backup interruption restricted to owned synthetic probe directories."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import history_backup  # noqa: E402
from custom_components.vestahome.history_installation import HistoryInstallation  # noqa: E402
from custom_components.vestahome.library_installation import InstallationRepository  # noqa: E402
from tools.validate import deny_network  # noqa: E402


def crash(*_args):
    os._exit(73)


def main():
    sys.addaudithook(deny_network)
    phase, directory = sys.argv[1:]
    directory = Path(directory).resolve()
    if not directory.is_dir() or not directory.name.startswith("vestahome-backup-probe-"):
        raise ValueError("Disposable backup fixture required")
    library = InstallationRepository(directory / "library.sqlite3")
    library.validate_startup()
    history = HistoryInstallation(directory / "history.sqlite3")
    if phase == "complete":
        validate = history_backup.validate_backup

        def completed(path):
            validate(path)
            crash()

        history_backup.validate_backup = completed
    elif phase in ("library.sqlite3", "history.sqlite3"):

        def copied(_directory, name):
            if name == phase:
                crash()

        history_backup._copied = copied
    else:
        raise ValueError("Unknown synthetic phase")
    history_backup.backup(history, library.repository, directory / "backup")
    raise AssertionError("Crash phase not reached")


if __name__ == "__main__":
    main()
