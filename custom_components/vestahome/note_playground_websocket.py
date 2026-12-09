"""Product dispatch and runtime setup for Playground Assistant Note."""

import hashlib
import logging
from pathlib import Path

from homeassistant.helpers.storage import Store

from .domain.history import HistoryError, identity
from .domain.message import NoteMessage, NoteMessageFormatError
from .library_websocket import _RequestLease
from .note_history_store import open_installed_note
from .note_playground import STORAGE_KEY, TARGET_ID, NotePlayground

_DATA_KEY = STORAGE_KEY
_LOGGER = logging.getLogger(__name__)
_LEASE = "vestahome_note_playground_request"
_BROWSER_PUBLICATIONS = "287cd023-7560-481b-944d-a3288a4ade46"


class UnavailableNoteStore:
    async def async_load(self):
        raise HistoryError("invalid_note_schedule_ledger")


async def setup_note_playground(hass, service):
    """Admit restored Note storage before the shared scheduler starts."""
    legacy_store = Store(hass, 1, _DATA_KEY, private=True)
    legacy_path = Path(hass.config.path(".storage", _DATA_KEY))

    def legacy_absent():
        try:
            legacy_path.lstat()
        except FileNotFoundError:
            return True
        return False

    from .activity import emit

    def activity(kind, **details):
        emit(hass, TARGET_ID, kind, note=True, **details)

    try:
        owner = await open_installed_note(
            service, legacy_store, legacy_absent=legacy_absent, activity=activity
        )
    except OSError, ValueError:
        _LOGGER.warning("Playground Assistant Note storage is unavailable.")
        owner = NotePlayground(UnavailableNoteStore())
    if owner is None:
        owner = NotePlayground(legacy_store, activity=activity)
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
    from .frontend_targets import shared_execution_required
    from .library_host import DATA_KEY

    try:
        if (
            set(msg) != {"id", "type", "product", "entry_id", "revision", "message", "operation"}
            or msg["entry_id"] != TARGET_ID
            or type(msg["revision"]) is not int
            or not 0 <= msg["revision"] < 2**53
        ):
            raise NoteMessageFormatError()
        operation = identity(msg["operation"])
        frame = NoteMessage.from_json(msg["message"])
    except NoteMessageFormatError, HistoryError:
        connection.send_error(msg["id"], "invalid_note", "Enter a valid Note frame.")
        return
    check = execution_guard(hass, connection, "publishing")

    def publish_admission():
        check()
        if shared_execution_required(hass.data.get(DATA_KEY)):
            raise HistoryError("connected_policy_required")

    await _note_request(
        hass,
        connection,
        msg["id"],
        operation=operation,
        revision=msg["revision"],
        frame=frame,
        publish_admission=publish_admission,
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

    try:
        admission()
        if operation is None:
            result = await owner.snapshot()
        else:

            async def check():
                admission()

            actor = hashlib.sha256(f"ha-browser-note:{user.id}".encode()).hexdigest()
            request = {
                "op": "publish_original" if frame is None else "publish_execute",
                "operation": operation,
                "collection": _BROWSER_PUBLICATIONS,
                "revision": revision,
                "frame": frame,
            }
            from .activity import CONTEXT

            result = await owner.publication(
                request,
                actor,
                check,
                publisher=user.id,
                admission=admission,
                activity_context=CONTEXT.get(),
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
