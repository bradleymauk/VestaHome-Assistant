"""Runtime data type shared by Home Assistant entry and platform hooks."""

from homeassistant.config_entries import ConfigEntry

from .coordinator import BoardCoordinator
from .playground import PlaygroundCoordinator

type VestaHomeConfigEntry = ConfigEntry[BoardCoordinator | PlaygroundCoordinator | None]
