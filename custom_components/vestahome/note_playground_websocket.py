"""Runtime setup for Playground Assistant Note."""

import logging

from .note_history_store import UnavailableNoteStore, open_installed_note
from .note_playground import STORAGE_KEY, TARGET_ID, NotePlayground

_DATA_KEY = STORAGE_KEY
_LOGGER = logging.getLogger(__name__)


async def setup_note_playground(hass, library):
    """Admit Note storage before the shared scheduler starts."""
    from uuid import uuid4

    from .activity import note_activity_entry, update_note_publication_status
    from .publication_activity import capture
    from .publication_events import PublicationEvents, current
    from .publish_actions_host import KEY as ACTIONS_KEY

    def action_provider():
        return hass.data.get(ACTIONS_KEY)

    events = PublicationEvents(hass, TARGET_ID, virtual=True)

    def publication_status():
        # Only a new settlement invokes this callback. Replayed outbox rows and
        # original reads never enter the live automation bus.
        if (attempt := current(owner)) is None:
            events.emit(str(uuid4()), "published", activity=False)
        else:
            attempt.settle("published", activity=False)
        try:
            if (entry := note_activity_entry(hass)) is not None:
                update_note_publication_status(hass, entry)
        except Exception:
            _LOGGER.warning("Note publication status could not be refreshed.")

    try:
        owner = await open_installed_note(
            library.service,
            activity=events.notify,
            action_provider=action_provider,
            publication_activity=lambda source: capture(
                library.service, TARGET_ID, note=True, source=source
            ),
            publication_status=publication_status,
        )
    except OSError, ValueError:
        _LOGGER.warning("Playground Assistant Note storage is unavailable.")
        owner = NotePlayground(UnavailableNoteStore())
    else:
        owner.publication_events = events
        library.history_error = None
    from .board_management import note_device
    from .board_settings_host import DATA_KEY
    from .domain.assistant_playground import ASSISTANT_PLAYGROUND_NOTE_NAME
    from .playground_presentation import board_display_name

    def native_area():
        board_owner = hass.data.get(DATA_KEY)
        manager = getattr(board_owner, "management", None)
        return note_device(manager.native.capture())[1] if manager is not None else None

    def native_name():
        entry = note_activity_entry(hass)
        if entry is None:
            return ASSISTANT_PLAYGROUND_NOTE_NAME
        return board_display_name(hass, entry, note=True)

    owner.native_area = native_area
    owner.native_name = native_name
    hass.data[_DATA_KEY] = owner
    return owner
