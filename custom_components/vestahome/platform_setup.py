"""Attribute HA-owned platform loading while retaining its awaited lifecycle."""

import logging
from contextlib import contextmanager
from threading import Lock
from time import perf_counter, process_time, thread_time

from .setup_timing import _write

_IMPORT_STAGES = frozenset(
    f"{name}_import"
    for name in ("binary_sensor", "button", "sensor", "calendar", "native_status", "entity")
)
_module_spans = {}
_span_lock = Lock()


def _import_boundary(started):
    finished = perf_counter()
    with _span_lock:
        spans = tuple(span for span in _module_spans.values() if span[1] >= started)
    # Concurrent entries can join an import already in progress. A negative
    # offset is truthful; never label it executor queue time or sum nested spans.
    first = min((span[0] for span in spans), default=None)
    last = max((span[1] for span in spans), default=None)
    _write(
        logging.WARNING if finished - started >= 1 else logging.DEBUG,
        "VH-IMPORT-BOUNDARY elapsed_ms=%.1f module_spans=%d first_body_ms=%.1f body_window_ms=%.1f tail_ms=%.1f",
        max(0.0, (finished - started) * 1000),
        len(spans),
        (first - started) * 1000 if first is not None else -1.0,
        (last - first) * 1000 if first is not None else -1.0,
        max(0.0, (finished - last) * 1000) if last is not None else -1.0,
    )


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
        "binary_sensor_import",
        "button_import",
        "sensor_import",
        "calendar_import",
        "native_status_import",
        "entity_import",
    ):
        raise ValueError("Invalid platform timing stage.")
    if scope not in ("callback", "board", "sensor_only") or cached not in (None, True, False):
        raise ValueError("Invalid platform timing context.")
    started, cpu_started, thread_started = perf_counter(), process_time(), thread_time()
    try:
        yield
    finally:
        finished = perf_counter()
        if stage in _IMPORT_STAGES:
            with _span_lock:
                _module_spans[stage] = (started, finished)
        elapsed = max(0.0, (finished - started) * 1000)
        _write(
            logging.WARNING if elapsed >= 1000 else logging.DEBUG,
            "VH-PLATFORM stage=%s elapsed_ms=%.1f scope=%s cached=%s process_cpu_ms=%.1f thread_cpu_ms=%.1f",
            stage,
            elapsed,
            scope,
            cached,
            max(0.0, (process_time() - cpu_started) * 1000),
            max(0.0, (thread_time() - thread_started) * 1000),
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
            from homeassistant.setup import SetupPhases, async_pause_setup

            started = perf_counter()
            try:
                # Preserve native wait accounting as well as its loader/futures.
                # Without this context our timing split charges import waits to
                # entry setup because native forwarding later sees cached modules.
                with async_pause_setup(hass, SetupPhases.WAIT_IMPORT_PLATFORMS):
                    await integration.async_get_platforms(platforms)
            finally:
                _import_boundary(started)
    with measure("forward", scope=scope):
        await hass.config_entries.async_forward_entry_setups(entry, platforms)
