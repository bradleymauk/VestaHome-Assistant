"""Portable virtual-target identity, independent of hardware and display names."""

from uuid import NAMESPACE_URL, uuid5

from .history import NOTE_HISTORY_TARGET
from .shared_settings import actor

ASSISTANT_PLAYGROUND_NAME = "Playground Assistant"
ASSISTANT_PLAYGROUND_NOTE_NAME = "Playground Assistant Note"
VIRTUAL_NOTE_PLAYBACK_TARGET_ID = str(uuid5(NAMESPACE_URL, NOTE_HISTORY_TARGET))
# The Note Schedule carrier reuses this UUID as its store identity.
VIRTUAL_NOTE_SCHEDULE_STORE_ID = VIRTUAL_NOTE_PLAYBACK_TARGET_ID
_IDENTITY_PREFIX = "urn:vestahome:assistant-playground:v1:"


def assistant_playground_identity(coordinator: object) -> str:
    """Derive one nonempty target UUID from the durable installation coordinator.

    History epochs, collections, native HA entry IDs and client identities are
    deliberately excluded: none may create a second virtual execution target.
    This is an identity, never an authentication or authorization credential.
    """
    return str(uuid5(NAMESPACE_URL, _IDENTITY_PREFIX + actor(coordinator)))
