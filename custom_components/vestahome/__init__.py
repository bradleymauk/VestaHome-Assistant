"""VestaHome Assistant package; HA entry hooks are loaded only by the platform."""


async def async_setup_entry(hass, entry):
    """Admit a coordinator only after a successful first read."""
    from homeassistant.const import CONF_API_KEY
    from homeassistant.exceptions import (
        ConfigEntryError,
    )

    from .const import CONF_ORIGIN
    from .coordinator import BoardCoordinator
    from .domain.configuration import ConnectionDraft, InvalidCredential, InvalidOrigin

    try:
        draft = ConnectionDraft(entry.data[CONF_ORIGIN], entry.data[CONF_API_KEY])
    except InvalidOrigin, InvalidCredential, KeyError:
        raise ConfigEntryError("Local API configuration or response is invalid.") from None
    coordinator = BoardCoordinator(hass, entry, draft)
    try:
        await coordinator.async_config_entry_first_refresh()
    except BaseException:
        # Includes caller cancellation: failed setup must not retain read/timer work.
        await coordinator.async_shutdown()
        raise
    entry.runtime_data = coordinator
    return True


async def async_unload_entry(hass, entry):
    """Drain the active read and timers before dropping current-state ownership."""
    await entry.runtime_data.async_shutdown()
    entry.runtime_data = None
    return True
