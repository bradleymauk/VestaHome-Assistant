"""Test-only process exits beneath an explicitly marked disposable root."""

import os
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from custom_components.vestahome import gateway_provisioning_store as storage  # noqa: E402
from custom_components.vestahome.library_adoption_receipts import (  # noqa: E402
    FILENAME,
    AdoptionReceiptStore,
)
from custom_components.vestahome.library_installation import InstallationRepository  # noqa: E402


def main():
    root, stage, operation = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    if (
        not root.is_absolute()
        or root.is_symlink()
        or (root / ".provision-test-root").read_bytes() != b"isolated-provisioning-v1\n"
        or stage not in {"intent", "identity", "ledger", "checkpoint", "receipts", "complete"}
        or str(UUID(operation)) != operation
    ):
        raise ValueError("Disposable fixture admission failed.")
    repository = InstallationRepository(root / "ha" / "vestahome" / "library.sqlite3")
    repository.validate_startup()
    collection = repository.repository._transaction(
        lambda catalog: catalog.connection.execute(
            "SELECT collection_id FROM collection"
        ).fetchone()[0]
    )
    target = storage.ProvisionTarget(
        root / "ha" / "vestahome" / "gateway",
        root / "checkpoint",
        "https://fixture.invalid/",
        collection,
    )
    receipts = AdoptionReceiptStore(repository.database._path.parent / FILENAME)

    class Permit:
        def claim(self):
            pass  # Only authority is synthetic; creation and admission are real.

    def exit_at(current):
        if current == stage:
            os._exit(73)

    storage._boundary = exit_at
    storage.provision(target, repository, receipts, operation, "fixture-admin", Permit())


if __name__ == "__main__":
    main()
