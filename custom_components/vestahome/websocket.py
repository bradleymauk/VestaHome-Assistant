"""Authenticated explicit sends; no recorded message state or service-call replay."""

import asyncio
import json

import probatio
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import callback

from .const import CONF_PLAYGROUND, DOMAIN
from .domain.history import NOTE_HISTORY_TARGET, HistoryError, identity
from .domain.library import LibraryError
from .domain.message import LogicalMessage, MessageFormatError, NoteMessage
from .domain.presentation import workspace_metadata
from .errors import LocalApiError, OperationBusy
from .frontend_targets import shared_execution_required, workspace_routes
from .library_websocket import _RequestLease
from .playground_presentation import board_display_name

SEND_COMMAND = f"{DOMAIN}/send"
GET_COMMAND = f"{DOMAIN}/current"
SUBSCRIBE_COMMAND = f"{DOMAIN}/subscribe"
CAPABILITIES_COMMAND = f"{DOMAIN}/capabilities"
REFRESH_COMMAND = f"{DOMAIN}/refresh"
MAX_CONNECTION_SUBSCRIPTIONS = 16
_OPTIONS = ("strategy", "step_interval_ms", "step_size")
_FIELDS = {"id", "type", "entry_id", "product", "operation"}


def _loaded_board(hass, entry_id):
    if type(entry_id) is not str or not 1 <= len(entry_id) <= 128:
        return None
    entry = hass.config_entries.async_get_entry(entry_id)
    coordinator = getattr(entry, "runtime_data", None)
    if (
        entry is None
        or entry.domain != DOMAIN
        or entry.state is not ConfigEntryState.LOADED
        or coordinator is None
        or coordinator.closed
    ):
        return None
    return entry, coordinator


def _snapshot(coordinator):
    """An explicit allowlist: no credential, origin, exception or draft fields."""
    state = {
        "current": json.loads(coordinator.data.to_json()),
        "read_success": coordinator.last_update_success,
        "stale": not coordinator.last_update_success,
        "last_observed_at": (
            coordinator.last_observed_at.isoformat() if coordinator.last_observed_at else None
        ),
        "publish_status": str(coordinator.publish_status),
        "readback_status": str(coordinator.readback_status),
        "history_status": getattr(coordinator, "history_status", "idle"),
    }
    if getattr(coordinator, "virtual", False):
        state["virtual"] = True
        state["playground_transition"] = coordinator.visual_transition
    return state


def _request_board(hass, connection, msg):
    board = _loaded_board(hass, msg.get("entry_id"))
    if board is not None and getattr(board[1], "product", "Flagship") != msg.get(
        "product", "Flagship"
    ):
        board = None
    if board is None:
        connection.send_error(msg["id"], "board_unavailable", "The selected board is not loaded.")
    return board


@websocket_api.websocket_command({probatio.Required("type"): CAPABILITIES_COMMAND})
@websocket_api.require_admin
@callback
def websocket_capabilities(hass, connection, msg):
    """Supply logical typing/display metadata, never native protocol mappings."""
    entries = hass.config_entries.async_entries(DOMAIN)
    from .board_settings_host import DATA_KEY as SETTINGS_KEY
    from .board_settings_host import board_visible
    from .const import CONF_PRODUCT
    from .library_host import DATA_KEY as LIBRARY_KEY
    from .workspace_status import workspace_status

    if len(entries) > 256:
        connection.send_error(msg["id"], "board_limit", "Too many configured boards.")
        return
    settings = hass.data.get(SETTINGS_KEY)
    admitted = settings is not None and settings.ready and not settings.closed
    profiles = dict(settings.state.profiles) if admitted else {}
    route = workspace_routes(hass)
    owner = hass.data.get(LIBRARY_KEY)
    if admitted:
        from .board_native import setup_appearance

        profiles = {
            entry.entry_id: appearance
            for entry in entries
            if (appearance := profiles.get(entry.entry_id, setup_appearance(entry))) is not None
        }
    loaded = set()
    boards, note_boards = [], []
    for entry in entries:
        entry_id = entry.entry_id
        target = _loaded_board(hass, entry_id)
        product = entry.data.get(CONF_PRODUCT, "Flagship")
        if target is None or getattr(target[1], "product", "Flagship") != product:
            continue
        loaded.add(entry_id)
        if not board_visible(hass, entry_id):
            continue
        row = {"entry_id": entry_id, "name": board_display_name(hass, entry)}
        row.update(route(entry_id, entry.data.get(CONF_PLAYGROUND) is True))
        if product == "Note":
            row.update(
                product="Note",
                appearance=profiles.get(entry_id, "Black"),
            )
            note_boards.append(row)
        elif product == "Flagship":
            if entry_id in profiles:
                row["appearance"] = profiles[entry_id]
            if entry.data.get(CONF_PLAYGROUND) is True:
                row["virtual"] = True
            if getattr(entry, "options", {}).get("special_bit") == "Degree":
                row["special_bit"] = "Degree"
            boards.append(row)
    connection.send_result(
        msg["id"],
        {
            "setup_status": workspace_status(entries, lambda entry: entry.entry_id in loaded),
            **(
                {"observation_version": 1}
                if getattr(
                    getattr(hass.data.get(LIBRARY_KEY), "refresh_changes", None),
                    "enabled",
                    False,
                )
                else {}
            ),
            "boards": boards,
            "note_boards": note_boards,
            **({"shared_execution": True} if admitted and shared_execution_required(owner) else {}),
            **(
                {
                    "preferred_entry_id": settings.state.preferred_for(
                        getattr(settings, "note_startup_revision", lambda: 0)()
                    )
                }
                if admitted
                else {}
            ),
            **(
                {"has_hidden_boards": True}
                if admitted
                and any(not settings.state.is_visible(entry.entry_id) for entry in entries)
                else {}
            ),
            **workspace_metadata(),
        },
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): REFRESH_COMMAND,
        probatio.Optional("entry_id"): object,
        probatio.Optional("product"): object,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_refresh(hass, connection, msg):
    """Explicit debounced refresh; cached get/subscribe remain network-free."""
    board = _request_board(hass, connection, msg)
    if board is None:
        return
    entry, coordinator = board
    stamp = _board_read_stamp(hass, entry)
    user = connection.user
    if user is None or not user.is_admin or not _can_observe_board(hass, entry, coordinator):
        connection.send_error(msg["id"], "board_unavailable", "The selected board is not loaded.")
        return
    refresh_failed = False
    try:
        await coordinator.async_request_refresh()
    except asyncio.CancelledError:
        if asyncio.current_task().cancelling():
            raise
        connection.send_error(msg["id"], "board_unavailable", "Board refresh was interrupted.")
        return
    except Exception:
        refresh_failed = True
    current = _loaded_board(hass, entry.entry_id)
    if current is None or current[0] is not entry or current[1] is not coordinator:
        connection.send_error(msg["id"], "board_unavailable", "Board connection changed.")
        return
    if (
        connection.user is not user
        or not user.is_admin
        or not _can_observe_board(hass, entry, coordinator)
        or _board_read_stamp(hass, entry) != stamp
    ):
        connection.send_error(msg["id"], "board_unavailable", "Board access changed.")
        return
    if refresh_failed or not coordinator.last_update_success:
        connection.send_error(msg["id"], "refresh_failed", "Unable to refresh the board.")
        return
    connection.send_result(msg["id"], _snapshot(coordinator))


@websocket_api.websocket_command(
    {
        probatio.Required("type"): GET_COMMAND,
        probatio.Optional("entry_id"): object,
        probatio.Optional("product"): object,
        probatio.Optional("operation"): object,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_get(hass, connection, msg):
    """Read cached Current or an actor-scoped original without reaching a device."""
    await _board_request(hass, connection, msg, writing=False)


def _can_observe_board(hass, entry, _coordinator):
    from .board_settings_host import board_visible

    return board_visible(hass, entry.entry_id)


def _board_read_stamp(hass, entry):
    from .board_settings_host import board_visibility_stamp

    return board_visibility_stamp(hass, entry.entry_id)


class BoardSubscription:
    """One connection/entry-owned stream with idempotent synchronous cleanup."""

    def __init__(self, hass, connection, message_id, entry, coordinator):
        from .board_settings_host import listen_board_visibility

        self.hass = hass
        self.connection = connection
        self.message_id = message_id
        self.entry = entry
        self.coordinator = coordinator
        self.user = connection.user
        self.visibility_stamp = _board_read_stamp(hass, entry)
        self.active = True
        self.sequence = 0
        self.previous = None
        self.remove = coordinator.async_add_presentation_listener(self.update, self.close)
        self.remove_visibility = listen_board_visibility(hass, entry.entry_id, self.update)

    @callback
    def __call__(self):
        if not self.active:
            return
        self.active = False
        self.remove()
        self.remove_visibility()
        # HA iterates this registry during disconnect and clears it afterward.
        # Only unsolicited terminal closure below may remove its own registry key.
        self.previous = None

    @callback
    def close(self, code="board_unavailable"):
        if not self.active:
            return
        self()
        self.connection.subscriptions.pop(self.message_id, None)
        self.connection.send_event(self.message_id, {"closed": True, "code": code})

    @callback
    def update(self):
        if not self.active:
            return
        user = self.connection.user
        if user is None or user is not self.user or not user.is_admin:
            self.close("unauthorized")
            return
        current = _loaded_board(self.hass, self.entry.entry_id)
        if current is None or current[0] is not self.entry or current[1] is not self.coordinator:
            self.close()
            return
        if (
            not _can_observe_board(self.hass, self.entry, self.coordinator)
            or _board_read_stamp(self.hass, self.entry) != self.visibility_stamp
        ):
            self.close("board_visibility_changed")
            return
        state = _snapshot(self.coordinator)
        if state == self.previous:
            return
        self.previous = state
        self.sequence += 1
        self.connection.send_event(self.message_id, {"sequence": self.sequence, "state": state})


@websocket_api.websocket_command(
    {
        probatio.Required("type"): SUBSCRIBE_COMMAND,
        probatio.Optional("entry_id"): object,
        probatio.Optional("product"): object,
    }
)
@websocket_api.require_admin
@callback
def websocket_subscribe(hass, connection, msg):
    """Acknowledge before the first cached snapshot; no device request on admission."""
    board = _request_board(hass, connection, msg)
    if board is None:
        return
    if not _can_observe_board(hass, *board):
        connection.send_error(
            msg["id"], "board_visibility_changed", "The selected board is unavailable."
        )
        return
    if (
        sum(isinstance(value, BoardSubscription) for value in connection.subscriptions.values())
        >= MAX_CONNECTION_SUBSCRIPTIONS
    ):
        connection.send_error(msg["id"], "subscription_limit", "Too many board subscriptions.")
        return
    try:
        subscription = BoardSubscription(hass, connection, msg["id"], *board)
    except LocalApiError:
        connection.send_error(msg["id"], "subscription_limit", "Too many board subscriptions.")
        return
    connection.subscriptions[msg["id"]] = subscription
    connection.send_result(msg["id"])
    subscription.update()


@websocket_api.websocket_command(
    {
        probatio.Required("type"): SEND_COMMAND,
        # Admission below provides payload-free errors instead of schema error
        # descriptions that may interpolate private submitted message values.
        probatio.Optional("entry_id"): object,
        probatio.Optional("message"): object,
        probatio.Optional("strategy"): object,
        probatio.Optional("step_interval_ms"): object,
        probatio.Optional("step_size"): object,
        probatio.Optional("quiet_override"): object,
        probatio.Optional("product"): object,
        probatio.Optional("revision"): object,
        probatio.Required("operation"): object,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_send(hass, connection, msg):
    """Send one immutable logical snapshot, never retry."""
    await _board_request(hass, connection, msg, writing=True)


async def _board_request(hass, connection, msg, *, writing):
    from .activity import begin_request, end_request
    from .computer_host import execution_guard
    from .native_publication import native_request
    from .note_playground import STORAGE_KEY
    from .transition_options import validate_note_transition, validate_transition

    entry_id, product = msg.get("entry_id"), msg.get("product", "Flagship")
    embedded = entry_id == NOTE_HISTORY_TARGET
    fields = _FIELDS
    if writing:
        fields = fields | {"message", *_OPTIONS, "revision" if embedded else "quiet_override"}
    if (
        msg.keys() - fields
        or product not in ("Flagship", "Note")
        or (embedded and product != "Note")
        or type(msg.get("quiet_override", False)) is not bool
    ):
        connection.send_error(msg["id"], "invalid_request", "Invalid board request.")
        return
    message, operation = None, None
    options = {key: msg[key] for key in _OPTIONS if key in msg}
    try:
        if writing or "operation" in msg:
            operation = identity(msg.get("operation"))
        if writing:
            if embedded and (
                type(msg.get("revision")) is not int or not 0 <= msg["revision"] < 2**53
            ):
                raise HistoryError("invalid_revision")
            note = product == "Note"
            message = (NoteMessage if note else LogicalMessage).from_json(msg.get("message"))
            (validate_note_transition if note else validate_transition)(**options)
    except (HistoryError, MessageFormatError, LocalApiError) as error:
        code = "invalid_note" if writing and embedded else getattr(error, "code", "invalid_request")
        connection.send_error(msg["id"], code, "Invalid board request.")
        return

    if embedded:
        entry, coordinator = None, hass.data.get(STORAGE_KEY)
    else:
        board = _request_board(hass, connection, msg)
        if board is None:
            return
        entry, coordinator = board

    # Current may overlap a publication, but never another request in its slot.
    key = ("vestahome_board", entry_id, operation is None)
    unavailable = "note_unavailable" if embedded else "board_unavailable"
    if coordinator is None:
        connection.send_error(msg["id"], unavailable, "The selected board is unavailable.")
        return
    if key in connection.subscriptions:
        connection.send_error(msg["id"], OperationBusy.code, "A board request is in progress.")
        return
    user = connection.user
    actor = getattr(user, "id", None)
    lease = connection.subscriptions[key] = _RequestLease()

    def authorize(_execution):
        if (
            not lease.active
            or connection.subscriptions.get(key) is not lease
            or user is None
            or connection.user is not user
            or not user.is_admin
            or getattr(user, "id", None) != actor
        ):
            raise LibraryError("unauthorized")
        if computer_check is not None:
            computer_check()

    activity = None
    try:
        computer_check = execution_guard(hass, connection, "publishing") if operation else None
        if writing:
            activity = begin_request(connection, msg)
        result = await native_request(
            hass,
            entry_id,
            entry,
            coordinator,
            message,
            product=product,
            lookup=lambda: _loaded_board(hass, entry_id),
            authorize=authorize,
            actor=actor,
            operation=operation,
            options=options,
            quiet_override=msg.get("quiet_override", False),
            revision=msg.get("revision"),
            snapshot=_snapshot,
            browser=True,
        )
        if embedded:
            if not result["visible"]:
                # Hidden originals retain only the outcome, never private display data.
                result = {
                    k: v
                    for k, v in result.items()
                    if k not in ("profile", "name", "rotation_transition")
                }
                result["frame"] = NoteMessage.blank().to_data()
        elif writing:
            result = {
                "publish_status": result.board_status.value,
                "operation": operation,
                **({"virtual": True} if getattr(coordinator, "virtual", False) else {}),
            }
        elif operation:
            result = {"operation": operation, "entry_id": entry_id, "state": result}
        connection.send_result(msg["id"], result)
    except asyncio.CancelledError:
        if asyncio.current_task().cancelling():
            raise
        if lease.active:
            connection.send_error(
                msg["id"],
                str(getattr(coordinator, "publish_status", unavailable)),
                "Board request interrupted.",
            )
    except Exception as error:
        # Never hand private exception text or locals to HA's generic WS logger.
        if lease.active:
            code = unavailable
            if isinstance(error, LibraryError) and error.code == "unauthorized":
                code = "unauthorized"
            elif not embedded and writing:
                code = (
                    error.code
                    if isinstance(error, (LibraryError, LocalApiError))
                    else "send_failed"
                )
            elif not embedded and operation:
                code = "original_unavailable"
            connection.send_error(
                msg["id"], code, "Board request not confirmed. Do not retry automatically."
            )
    finally:
        if activity is not None:
            end_request(activity)
        lease()
        if connection.subscriptions.get(key) is lease:
            del connection.subscriptions[key]
