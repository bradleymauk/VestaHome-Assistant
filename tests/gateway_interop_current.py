"""Seed one typed, observed frame on a disposable coordinator without I/O."""

from unittest.mock import AsyncMock

from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage


def seed_current(coordinator, *, note):
    coordinator.data = NoteMessage.blank() if note else LogicalMessage.blank()
    coordinator.last_update_success = True
    coordinator.async_request_refresh = AsyncMock()
