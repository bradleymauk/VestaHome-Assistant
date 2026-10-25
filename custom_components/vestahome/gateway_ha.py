"""HA callback-affinity principal adapter; the read-only connection check reuses it."""

import time

from homeassistant.core import callback

from .gateway_principal import HaPrincipal
from .gateway_reviewer import HaReviewer


async def async_bind_principal(hass, connection, owner, is_current, *, now=time.time):
    """Bind actual HA APIs without dispatching identity events to an executor."""

    return await _bind(HaPrincipal, hass, connection, owner, is_current, now)


async def async_bind_reviewer(hass, connection, owner, is_current, *, now=time.time):
    """Only a normal browser administrator can review dedicated-client requests."""
    return await _bind(HaReviewer, hass, connection, owner, is_current, now)


async def _bind(principal_type, hass, connection, owner, is_current, now):
    def listen(event_type, listener):
        @callback
        def changed(event):
            listener(event)

        return hass.bus.async_listen(event_type, changed)

    return await principal_type.bind(hass, connection, owner, is_current, listen=listen, now=now)
