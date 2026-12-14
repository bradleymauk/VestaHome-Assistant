"""Test-only process exits beneath an explicitly marked disposable root."""

import os
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.vestahome import gateway_provisioning_store as storage  # noqa: E402
from custom_components.vestahome.library_installation import InstallationRepository  # noqa: E402


def main():
    def deny_network(event, _arguments):
        if event.startswith("socket."):
            raise PermissionError("No sockets in the isolated provisioning probe.")

    sys.addaudithook(deny_network)
    root, stage, operation = Path(sys.argv[1]), *sys.argv[2:]
    if (
        not root.is_absolute()
        or root.is_symlink()
        or (root / ".provision-test-root").read_bytes() != b"isolated-provisioning-v1\n"
        or stage
        not in {
            "before_intent_commit",
            "intent",
            "identity",
            "ledger",
            "checkpoint",
            "before_complete_commit",
            "complete",
        }
        or str(UUID(operation)) != operation
    ):
        raise ValueError("Disposable fixture admission failed.")
    repository = InstallationRepository(root / "ha" / "vestahome" / "library.sqlite3")
    repository.validate_startup()
    collection = storage.library_collection(repository)
    target = storage.ProvisionTarget(
        root / "ha" / "vestahome" / "gateway",
        root / "checkpoint",
        "https://fixture.invalid/",
        collection,
    )

    class Permit:
        def claim(self):
            pass  # Only authority is synthetic; creation and admission are real.

    def exit_at(current):
        if current == stage:
            os._exit(73)

    storage._boundary = exit_at
    storage.provision(target, repository, operation, "fixture-admin", Permit())


if __name__ == "__main__":
    main()
