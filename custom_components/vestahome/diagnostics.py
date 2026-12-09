"""Content-free native config entry diagnostics."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .const import CONF_PLAYGROUND
from .library_host import DATA_KEY

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .native_entry import VestaHomeConfigEntry

_LIBRARY_STATES = frozenset({"new", "starting", "ready", "failed", "closing", "closed"})


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VestaHomeConfigEntry
) -> dict[str, dict[str, bool | str | None]]:
    """Read only allowlisted state. Never serialize entries, devices or records."""
    runtime = getattr(entry, "runtime_data", None)
    owner = hass.data.get(DATA_KEY)
    state = owner.service.state if owner is not None else None
    return {
        "board": {
            "virtual": entry.data.get(CONF_PLAYGROUND) is True,
            "loaded": runtime is not None and not runtime.closed,
            "last_update_succeeded": (
                runtime.last_update_success is True if runtime is not None else None
            ),
        },
        "library": {
            "state": state if state in _LIBRARY_STATES else "unavailable",
            "admission_failed": owner is not None and owner.error is not None,
            "history_admission_failed": owner is not None and owner.history_error is not None,
        },
    }
