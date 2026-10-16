"""Memory-only HA command clients; no socket, HTTP server or real user."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

from homeassistant.components.websocket_api.connection import ActiveConnection


class Responses(list):
    """Event-gated replies also wait for HA background command responders."""

    def __init__(self):
        super().__init__()
        self.received = asyncio.Event()

    def append(self, value):
        super().append(value)
        self.received.set()


def connection(hass, *, admin=True):
    responses = Responses()

    def receive(data):
        responses.append(json.loads(data) if isinstance(data, (str, bytes)) else data)

    user = SimpleNamespace(is_admin=admin, name="Synthetic user", id="synthetic-user")
    client = ActiveConnection(Mock(), hass, receive, user, None, None)
    return client, responses
