"""Candidate typed exchange correlation; never permission or transport proof.

An installed adapter must supply actual socket facts and enforce the separate
principal, approval, scope and board authority. This owner performs no I/O.
"""

import re
from dataclasses import dataclass

from .gateway_approvals import MAX_REVISION, protected_root
from .gateway_authorization import _identity


@dataclass(frozen=True, repr=False)
class PairingReply:
    origin: str | None
    coordinator: str | None
    client: str | None
    challenge: str | None
    epoch: str | None
    state: str | None


def _epoch(value):
    if type(value) is not str or re.fullmatch(r"0|[1-9][0-9]{0,18}", value) is None:
        return None
    number = int(value)
    return number if number <= MAX_REVISION else None


def _id(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value) is not None


class PairingBinding:
    """Explicitly confirmed root/coordinator, one current local callback owner."""

    def __init__(self, origin, coordinator):
        self._origin = protected_root(origin)
        self._coordinator = _identity(coordinator)
        self._generation = 0
        self._pending = None

    def begin(self, operation, client, challenge, epoch, confirmed):
        previous = _epoch(epoch)
        valid_operation = (
            operation == "pair"
            and previous == 0
            or operation in ("resume", "unpair")
            and previous is not None
            and previous > 0
        )
        if (
            confirmed is not True
            or self._generation == MAX_REVISION
            or not _id(client)
            or not _id(challenge)
            or not valid_operation
        ):
            return 0
        self._generation += 1
        self._pending = (operation, client, challenge, previous, self._generation)
        return self._generation

    def accept(self, generation, protected_transport, authenticated, reply):
        pending = self._pending
        if pending is None or type(generation) is not int or pending[4] != generation:
            return False, False
        self._pending = None
        if type(reply) is not PairingReply:
            return False, False
        epoch = _epoch(reply.epoch)
        if (
            protected_transport is not True
            or authenticated is not True
            or reply.origin != self._origin
            or reply.coordinator != self._coordinator
            or reply.client != pending[1]
            or reply.challenge != pending[2]
            or epoch is None
            or epoch == 0
        ):
            return False, False
        operation, _, _, previous, _ = pending
        if operation == "pair":
            accepted = reply.state == "approved"
        elif operation == "resume":
            accepted = reply.state == "resumed" and epoch == previous
        else:
            accepted = reply.state == "unpaired" and epoch == previous
        return accepted, accepted and operation != "unpair"

    def cancel(self):
        """Invalidate local acceptance, never claim remote rollback."""
        self._pending = None
