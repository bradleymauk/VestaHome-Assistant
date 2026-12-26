"""Direct HA delivery identity, scoped independently of paired computer permits."""

import hashlib
import json
from functools import partial
from uuid import UUID, uuid5

from .domain.library import LibraryError, _identity
from .publication_originals import VirtualOriginal

_NAMESPACE = UUID("c4929248-e17e-4a22-8896-001983c4b9ca")


def _binding(actor, entry_id, product, virtual):
    if not isinstance(actor, str) or not actor:
        raise LibraryError("unauthorized")
    # Config entry IDs need not be UUIDs. Keep their native identity independent
    # of a changeable name, room, ordering or connected target assignment.
    return (
        hashlib.sha256(f"ha-direct:{actor}".encode()).hexdigest(),
        str(uuid5(_NAMESPACE, f"{product}:{virtual}:{entry_id}")),
    )


def _verify(original, actor, target):
    if original is None:
        return None
    receipt = original["receipt"]
    if (
        original["actor"] != actor
        or receipt["target"] != target
        or receipt["collection"] != str(_NAMESPACE)
    ):
        raise LibraryError("unauthorized")
    return receipt


async def lookup(service, operation, actor, entry_id, product, virtual):
    """Only return the outcome for the exact administrator, product and native target."""
    value = await service._read(
        service._history_owner().read_publication_original, _identity(operation)
    )
    receipt = _verify(value, *_binding(actor, entry_id, product, virtual))
    return receipt["state"] if receipt is not None else None


async def reserve(
    service, operation, actor, entry_id, product, virtual, message, options, override
):
    operation = _identity(operation)
    digest, target = _binding(actor, entry_id, product, virtual)
    fingerprint = hashlib.sha256(
        json.dumps([message.to_data(), options, override], sort_keys=True).encode()
    ).hexdigest()
    receipt = dict(
        operation=operation,
        permit=operation,
        collection=str(_NAMESPACE),
        target=target,
        name="",
        zone="",
        quiet_blocked=False,
        fingerprint=fingerprint,
        state="published",
    )
    history = service._history_owner()
    if virtual:
        # A duplicate also fails at INSERT if it races this preliminary read.
        previous = await service._read(history.read_publication_original, operation)
        original = VirtualOriginal(digest, receipt)
    else:
        previous = await service._call(
            partial(
                history.retain_publication_original,
                digest,
                dict(receipt, state="uncertain"),
                first=True,
            )
        )
        original = (digest, receipt)
    verified = _verify(previous, digest, target)
    if verified is not None:
        if verified != receipt:
            raise LibraryError("publication_not_confirmed")
        return None
    return original


async def block_unsent(service, original):
    actor, receipt = original
    await service._call(
        partial(
            service._history_owner().retain_publication_original,
            actor,
            dict(receipt, state="blocked"),
            first=False,
        )
    )
