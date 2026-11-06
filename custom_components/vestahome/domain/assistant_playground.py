"""Portable virtual-target identity, independent of hardware and display names."""

from uuid import NAMESPACE_URL, uuid5

from .shared_settings import actor

ASSISTANT_PLAYGROUND_NAME = "Playground Assistant"
_IDENTITY_PREFIX = "urn:vestahome:assistant-playground:v1:"


def assistant_playground_identity(coordinator):
    """Derive one nonempty target UUID from the durable installation coordinator.

    History epochs, collections, native HA entry IDs and client identities are
    deliberately excluded: none may create a second virtual execution target.
    This is an identity, never an authentication or authorization credential.
    """
    return str(uuid5(NAMESPACE_URL, _IDENTITY_PREFIX + actor(coordinator)))
