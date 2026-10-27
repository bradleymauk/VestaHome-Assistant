"""Test-only process exit at real SQLite boundaries in a marked disposable root."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.domain.shared_settings import identity  # noqa: E402
from custom_components.vestahome.shared_settings_store import SharedSettingsStore  # noqa: E402
from tests.test_shared_settings import BOARDS, CONTEXT, ZONES, Permit, initial, next_state  # noqa: E402


def main():
    if len(sys.argv) != 4:
        raise ValueError("Explicit isolated fixture required.")
    directory = Path(sys.argv[1])
    operation = identity(sys.argv[2])
    stage = sys.argv[3]
    if (
        not directory.is_absolute()
        or (directory / ".shared-settings-test").read_bytes() != b"1\n"
        or stage not in {"before-commit", "after-commit"}
    ):
        raise ValueError("Invalid isolated fixture.")

    class ExitPermit(Permit):
        def claim(self):
            if stage == "before-commit":
                os._exit(73)
            super().claim()

    store = SharedSettingsStore(directory / "authority", CONTEXT)
    store.update(
        operation, "admin-a", initial(), next_state(initial()), BOARDS, ZONES, ExitPermit()
    )
    os._exit(73)


if __name__ == "__main__":
    main()
