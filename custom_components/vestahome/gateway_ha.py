"""HA callback-affinity adapter, deliberately not registered by setup."""

import time

from homeassistant.core import callback

from .gateway_principal import HaPrincipal


async def async_bind_principal(hass, connection, owner, is_current, *, now=time.time):
    """Bind actual HA APIs without dispatching identity events to an executor."""

    def listen(event_type, listener):
        @callback
        def changed(event):
            listener(event)

        return hass.bus.async_listen(event_type, changed)

    return await HaPrincipal.bind(hass, connection, owner, is_current, listen=listen, now=now)
