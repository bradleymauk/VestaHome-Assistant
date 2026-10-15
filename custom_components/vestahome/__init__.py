"""VestaHome Assistant package; HA entry hooks are loaded only by the platform."""


async def async_setup_entry(hass, entry):
    """Validate again on load; retain only logical current state in memory."""
    from homeassistant.const import CONF_API_KEY
    from homeassistant.exceptions import (
        ConfigEntryAuthFailed,
        ConfigEntryError,
        ConfigEntryNotReady,
    )

    from .connection import async_verify_connection
    from .const import CONF_ORIGIN
    from .domain.configuration import ConnectionDraft, InvalidCredential, InvalidOrigin
    from .errors import CannotConnect, InvalidAuth, LocalApiError

    try:
        draft = ConnectionDraft(entry.data[CONF_ORIGIN], entry.data[CONF_API_KEY])
        entry.runtime_data = await async_verify_connection(hass, draft)
    except InvalidAuth:
        raise ConfigEntryAuthFailed("Local API authentication failed.") from None
    except CannotConnect:
        raise ConfigEntryNotReady("Local API connection unavailable.") from None
    except InvalidOrigin, InvalidCredential, LocalApiError, KeyError:
        raise ConfigEntryError("Local API configuration or response is invalid.") from None
    return True


async def async_unload_entry(hass, entry):
    """Release the current-state reference; this slice owns no background jobs."""
    entry.runtime_data = None
    return True
