"""Private originating-computer references and current linked-user presentation."""

import hashlib
from uuid import NAMESPACE_URL, uuid5

from .connected_role_store import canonical

PREFIX = "vhc_"
ASSISTANT_ACTOR = "vestahome_assistant"
ASSISTANT_NAME = "VestaHome Assistant"


def assistant_group(collection):
    """Stable Assistant ownership within a collection, separate from HA login authority."""
    return uuid5(NAMESPACE_URL, f"vestahome:{collection}:assistant")


def computer_actor(client):
    """Keep provenance distinguishable when a computer/profile is later unavailable."""
    return PREFIX + hashlib.sha256(client.encode("utf-8")).hexdigest()


def content_actor(actor):
    """The controller has one product identity. Original checks still use the login digest."""
    return ASSISTANT_ACTOR if actor.controller else computer_actor(actor.client)


def schedule_creator_actor(record):
    """Attribute a scheduled publication to its creator, independent of execution approval."""
    creator = record.get("ownership", {}).get("creator")
    if creator is None or creator == ASSISTANT_ACTOR:
        return creator
    return computer_actor(creator)


def resolve(actor, value):
    for client, computer in value["computers"].items():
        if actor in (client, computer_actor(client)):
            profile = value.get("customizations", {}).get(canonical(value, computer["group"]))
            return None if profile is None else dict(name=profile["name"], accent=profile["accent"])
    # An unresolved originating client never becomes Assistant. Native HA
    # references keep the product's existing fixed-name presentation.
    return None if actor.startswith(PREFIX) else dict(name=ASSISTANT_NAME, accent=None)
