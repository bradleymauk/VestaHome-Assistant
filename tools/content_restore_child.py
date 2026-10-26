"""Abrupt-exit fixture over explicitly named sibling temporary directories only."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import content_backup as backup  # noqa: E402


def deny_network(event, _arguments):
    if event.startswith("socket."):
        raise PermissionError("No sockets in restore probe.")


def main():
    source, destination, phase = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    if (
        not source.is_absolute()
        or source.parent != destination.parent
        or not source.parent.name.startswith("vestahome-content-backup-")
        or not destination.name.startswith("crash-")
        or phase
        not in (*backup.ALL_DATABASES, backup.PROFILES, backup.REMOVALS, "complete", "activated")
    ):
        raise ValueError("Invalid isolated restore probe.")
    sys.addaudithook(deny_network)

    def stop(_directory, name):
        if name == phase:
            os._exit(73)

    backup._phase = stop
    if len(sys.argv) == 5 and sys.argv[4] == "backup":
        backup.backup(source, destination)
        raise ValueError("Missing backup probe phase.")
    identity = backup.restore_backup(source, destination)
    backup.activate_restore(destination, identity, confirm=True)
    raise ValueError("Missing restore probe phase.")


if __name__ == "__main__":
    main()
