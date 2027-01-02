"""HA-managed IPv4 connector with private request/session state."""

import socket
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Literal, TypedDict, Unpack

from aiohttp import ClientSession, ClientTimeout, DummyCookieJar, TraceConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from ._protocol import publication_payload
from .client import _async_send_payload, async_read_message, async_read_note_message
from .domain.configuration import ConnectionDraft
from .domain.message import LogicalMessage, NoteMessage


class _SessionOptions(TypedDict, total=False):
    timeout: ClientTimeout
    trace_configs: list[TraceConfig]


async def async_verify_connection(
    hass: HomeAssistant,
    draft: ConnectionDraft,
    *,
    product: Literal["Flagship", "Note"] = "Flagship",
) -> LogicalMessage | NoteMessage:
    """Read only, without ambient proxies, cookies or persistent default keys."""
    if product not in ("Flagship", "Note"):
        raise ValueError("Unsupported physical board product.")
    with _private_session(hass) as session:
        if product == "Note":
            return await async_read_note_message(session, draft)
        return await async_read_message(session, draft)


async def async_publish_message(
    hass: HomeAssistant,
    draft: ConnectionDraft,
    message: LogicalMessage | NoteMessage,
    *,
    strategy=None,
    step_interval_ms=None,
    step_size=None,
) -> None:
    """Validate before session allocation; no readback, state mutation or retry."""
    payload = publication_payload(
        message, strategy=strategy, step_interval_ms=step_interval_ms, step_size=step_size
    )
    with _private_session(hass) as session:
        await _async_send_payload(session, draft, payload)


@contextmanager
def _private_session(
    hass: HomeAssistant,
    **options: Unpack[_SessionOptions],
) -> Iterator[ClientSession]:
    """Own the session state while Home Assistant retains the IPv4 connector."""
    session = async_create_clientsession(
        hass,
        auto_cleanup=False,
        family=socket.AF_INET,
        trust_env=False,
        cookie_jar=DummyCookieJar(),
        **options,
    )
    try:
        yield session
    finally:
        session.detach()
