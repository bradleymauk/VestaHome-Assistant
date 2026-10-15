"""HA-managed IPv4 connector with private request/session state."""

import socket

from aiohttp import DummyCookieJar
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .client import async_read_message
from .domain.configuration import ConnectionDraft
from .domain.message import LogicalMessage


async def async_verify_connection(hass: HomeAssistant, draft: ConnectionDraft) -> LogicalMessage:
    """Read only, without ambient proxies, cookies or persistent default keys."""
    session = async_create_clientsession(
        hass,
        auto_cleanup=False,
        family=socket.AF_INET,
        trust_env=False,
        cookie_jar=DummyCookieJar(),
    )
    try:
        return await async_read_message(session, draft)
    finally:
        # HA owns the shared connector; detach only this private session.
        session.detach()
