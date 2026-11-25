"""Attribute HA-owned platform loading while retaining its awaited lifecycle."""

import logging
from contextlib import contextmanager
from time import perf_counter, process_time

from .setup_timing import _write


@contextmanager
def measure(stage, *, scope="callback", cached=None):
    if stage not in (
        "lookup",
        "imports",
        "forward",
        "binary_sensor_callback",
        "button_callback",
        "sensor_callback",
        "entity_added",
    ):
        raise ValueError("Invalid platform timing stage.")
    if scope not in ("callback", "board", "sensor_only") or cached not in (None, True, False):
        raise ValueError("Invalid platform timing context.")
    started, cpu_started = perf_counter(), process_time()
    try:
        yield
    finally:
        elapsed = max(0.0, (perf_counter() - started) * 1000)
        _write(
            logging.WARNING if elapsed >= 1000 else logging.DEBUG,
            "VH-PLATFORM stage=%s elapsed_ms=%.1f scope=%s cached=%s process_cpu_ms=%.1f",
            stage,
            elapsed,
            scope,
            cached,
            max(0.0, (process_time() - cpu_started) * 1000),
        )


async def forward(hass, entry, platforms):
    from homeassistant.loader import async_get_integration

    # Same public loader/cache and sequence used by HA 2026.11.3 forwarding.
    # Splitting the await attributes imports separately from native registration.
    scope = "sensor_only" if len(platforms) == 1 else "board"
    with measure("lookup", scope=scope):
        integration = await async_get_integration(hass, entry.domain)
    loaded = integration.platforms_are_loaded(platforms)
    with measure("imports", scope=scope, cached=loaded):
        if not loaded:
            await integration.async_get_platforms(platforms)
    with measure("forward", scope=scope):
        await hass.config_entries.async_forward_entry_setups(entry, platforms)
