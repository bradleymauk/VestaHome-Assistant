"""Product dispatch and runtime setup for Playground Assistant Note."""

import logging

from .domain.history import HistoryError, identity
from .domain.message import NoteMessage, NoteMessageFormatError
from .library_websocket import _RequestLease
from .native_publication import capture_native_publication_context, native_virtual_note_publication
from .note_history_store import open_installed_note
from .note_playground import STORAGE_KEY, TARGET_ID, NotePlayground

_DATA_KEY = STORAGE_KEY
_LOGGER = logging.getLogger(__name__)
_LEASE = "vestahome_note_playground_request"


class UnavailableNoteStore:
    async def async_load(self):
        raise HistoryError("invalid_note_schedule_ledger")


async def setup_note_playground(hass, library):
    """Admit restored Note storage before the shared scheduler starts."""
    from .activity import emit, note_activity_entry, update_note_publication_status
    from .publication_activity import capture
    from .publish_actions_host import KEY as ACTIONS_KEY

    def activity(kind, **details):
        emit(hass, TARGET_ID, kind, note=True, **details)

    def action_provider():
        return hass.data.get(ACTIONS_KEY)

    def publication_status():
        try:
            if (entry := note_activity_entry(hass)) is not None:
                update_note_publication_status(hass, entry)
        except Exception:
            _LOGGER.warning("Note publication status could not be refreshed.")

    try:
        owner = await open_installed_note(
            library.service,
            activity=activity,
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
        library.history_error = None
    hass.data[_DATA_KEY] = owner
    return owner


async def note_current(hass, connection, msg):
    """Read the exact Note target on the common administrator current route."""
    required = {"id", "type", "product", "entry_id"}
    try:
        if not required <= msg.keys() <= required | {"operation"} or msg["entry_id"] != TARGET_ID:
            raise HistoryError("invalid_request")
        operation = identity(msg["operation"]) if "operation" in msg else None
    except HistoryError:
        connection.send_error(msg["id"], "invalid_request", "Invalid board read request.")
        return
    await _note_request(hass, connection, msg["id"], operation=operation)


async def note_send(hass, connection, msg):
    """Compare and commit a Note frame. Keep the original draft on a stale revision."""
    from .computer_host import execution_guard
    from .errors import InvalidTransition
    from .transition_options import validate_note_transition

    try:
        fields = {"id", "type", "product", "entry_id", "revision", "message", "operation"}
        options = {
            key: msg[key] for key in ("strategy", "step_interval_ms", "step_size") if key in msg
        }
        if (
            set(msg) - options.keys() != fields
            or msg["entry_id"] != TARGET_ID
            or type(msg["revision"]) is not int
            or not 0 <= msg["revision"] < 2**53
        ):
            raise NoteMessageFormatError()
        operation = identity(msg["operation"])
        frame = NoteMessage.from_json(msg["message"])
        validate_note_transition(**options)
    except NoteMessageFormatError, HistoryError, InvalidTransition:
        connection.send_error(msg["id"], "invalid_note", "Enter a valid Note frame.")
        return
    await _note_request(
        hass,
        connection,
        msg["id"],
        operation=operation,
        revision=msg["revision"],
        frame=frame,
        publish_admission=execution_guard(hass, connection, "publishing"),
        transition=options,
    )


async def _note_request(
    hass,
    connection,
    message_id,
    *,
    operation=None,
    revision=None,
    frame=None,
    publish_admission=None,
    transition=None,
):
    owner, user = hass.data.get(_DATA_KEY), connection.user
    # Current viewers can share an authorized read without taking the
    # original-outcome slot. The Note store still serializes the snapshot.
    lease_key = _LEASE if operation is not None else _LEASE + "_current"
    if owner is None or lease_key in connection.subscriptions:
        connection.send_error(message_id, "note_unavailable", "Playground Note is unavailable.")
        return
    lease = _RequestLease()
    connection.subscriptions[lease_key] = lease
    current = None

    def admission():
        if (
            not lease.active
            or user is None
            or connection.user is not user
            or not user.is_admin
            or hass.data.get(_DATA_KEY) is not owner
        ):
            raise HistoryError("unauthorized")
        if publish_admission is not None:
            publish_admission()
        if current is not None:
            current()

    try:
        if frame is not None:
            _, _, current = capture_native_publication_context(hass, standalone_only=True)
        admission()
        if operation is None:
            result = await owner.snapshot()
        else:
            result = await native_virtual_note_publication(
                owner,
                user.id,
                operation,
                admission,
                revision=revision,
                frame=frame,
                transition=transition,
            )
        admission()
        connection.send_result(message_id, result)
    except (OSError, ValueError) as error:
        if lease.active:
            if isinstance(error, HistoryError) and error.code == "unauthorized":
                connection.send_error(message_id, "unauthorized", "Playground Note access changed.")
            else:
                connection.send_error(
                    message_id, "note_unavailable", "Playground Note is unavailable."
                )
    finally:
        if connection.subscriptions.get(lease_key) is lease:
            del connection.subscriptions[lease_key]
        lease()
