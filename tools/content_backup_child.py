"""Abrupt-exit fixture over explicitly named sibling temporary directories only."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import content_backup as backup  # noqa: E402


def deny_network(event, _arguments):
    if event.startswith("socket."):
        raise PermissionError("No sockets in backup probe.")


def main():
    source, destination, phase = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    if (
        len(sys.argv) != 4
        or not source.is_absolute()
        or source.parent != destination.parent
        or not source.parent.name.startswith("vestahome-content-backup-")
        or not destination.name.startswith("crash-")
        or phase not in (*backup.BACKUP_DATABASES, "complete")
    ):
        raise ValueError("Invalid isolated backup probe.")
    sys.addaudithook(deny_network)

    def stop(_directory, name):
        if name == phase:
            os._exit(73)

    backup._phase = stop
    backup.backup(source, destination)
    raise ValueError("Missing backup probe phase.")


if __name__ == "__main__":
    main()
