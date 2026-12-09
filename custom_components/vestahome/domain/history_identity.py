"""Content-kind separated opaque History selection/visibility identities."""

import hashlib
from uuid import UUID


def history_key(kind: str, identity: str) -> str:
    if (
        kind not in {"board", "rotation"}
        or str(UUID(identity)) != identity
        or UUID(identity).int == 0
    ):
        raise ValueError("invalid_history_identity")
    digest = hashlib.sha256(f"vestahome-history-v1:{kind}:{identity}".encode()).digest()
    return str(UUID(bytes=digest[:16], version=8))
