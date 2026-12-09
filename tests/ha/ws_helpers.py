"""Memory-only HA command clients; no socket, HTTP server or real user."""

import asyncio
import json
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


def connection(hass, *, admin=True, user=None):
    responses = Responses()

    def receive(data):
        responses.append(json.loads(data) if isinstance(data, (str, bytes)) else data)

    # Actual disposable HA auth, without a socket or JWT. Reviewer checks remain.
    principals = hass.data["vestahome_test_principals"]
    if user is None:
        user, token = principals[admin]
    else:
        token = next(
            value for value in user.refresh_tokens.values() if value.token_type == "normal"
        )
    client = ActiveConnection(Mock(), hass, receive, user, token, None)
    return client, responses
