"""HA-managed IPv4 connector with private request/session state."""

import socket
from contextlib import contextmanager

from aiohttp import DummyCookieJar
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from ._protocol import encode_message
from .client import _async_send_payload, async_read_message
from .domain.configuration import ConnectionDraft
from .domain.message import LogicalMessage


async def async_verify_connection(hass: HomeAssistant, draft: ConnectionDraft) -> LogicalMessage:
    """Read only, without ambient proxies, cookies or persistent default keys."""
    with _private_session(hass) as session:
        return await async_read_message(session, draft)


async def async_publish_message(
    hass: HomeAssistant,
    draft: ConnectionDraft,
    message: LogicalMessage,
    *,
    strategy=None,
    step_interval_ms=None,
    step_size=None,
) -> None:
    """Validate before session allocation; no readback, state mutation or retry."""
    payload = encode_message(
        message, strategy=strategy, step_interval_ms=step_interval_ms, step_size=step_size
    )
    with _private_session(hass) as session:
        await _async_send_payload(session, draft, payload)


@contextmanager
def _private_session(hass):
    """Each operation owns private state; HA retains its IPv4 connector."""
    session = async_create_clientsession(
        hass,
        auto_cleanup=False,
        family=socket.AF_INET,
        trust_env=False,
        cookie_jar=DummyCookieJar(),
    )
    try:
        yield session
    finally:
        # HA owns the shared connector; detach only this private session.
        session.detach()
