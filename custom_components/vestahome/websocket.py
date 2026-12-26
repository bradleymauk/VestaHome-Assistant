"""Authenticated explicit sends; no recorded message state or service-call replay."""

import asyncio
import json

import probatio
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import callback

from .const import CONF_PLAYGROUND, DOMAIN
from .domain.history import NOTE_HISTORY_TARGET
from .domain.library import LibraryError
from .domain.message import LogicalMessage, MessageFormatError, NoteMessage
from .domain.presentation import workspace_metadata
from .errors import LocalApiError
from .frontend_targets import shared_execution_required, workspace_routes
from .playground_presentation import board_display_name

SEND_COMMAND = f"{DOMAIN}/send"
GET_COMMAND = f"{DOMAIN}/current"
SUBSCRIBE_COMMAND = f"{DOMAIN}/subscribe"
CAPABILITIES_COMMAND = f"{DOMAIN}/capabilities"
REFRESH_COMMAND = f"{DOMAIN}/refresh"
MAX_CONNECTION_SUBSCRIPTIONS = 16
_OPTIONS = ("strategy", "step_interval_ms", "step_size")
_FIELDS = {"id", "type", "entry_id", "message", "quiet_override", *_OPTIONS}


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
            **(
                {"virtual_note_connected": True}
                if admitted and shared_execution_required(owner)
                else {}
            ),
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
    """Read the cached Flagship state or the stored Note without reaching a device."""
    if msg.get("product") == "Note" and msg.get("entry_id") == NOTE_HISTORY_TARGET:
        from .note_playground_websocket import note_current

        await note_current(hass, connection, msg)
        return
    if msg.get("product", "Flagship") not in ("Flagship", "Note"):
        connection.send_error(msg["id"], "invalid_request", "Invalid board read request.")
        return
    if (board := _request_board(hass, connection, msg)) is not None:
        user = connection.user
        if user is None or not user.is_admin or not _can_observe_board(hass, *board):
            connection.send_error(
                msg["id"], "board_unavailable", "The selected board is not loaded."
            )
            return
        if "operation" in msg:
            from .computer_host import execution_guard
            from .library_host import DATA_KEY
            from .native_publication import is_current_target
            from .native_publication_original import lookup

            entry, coordinator = board
            owner = hass.data.get(DATA_KEY)
            try:
                product = msg.get("product", "Flagship")
                stamp = _board_read_stamp(hass, entry)
                check = execution_guard(hass, connection, "publishing")
                check()
                state = await lookup(
                    owner.service,
                    msg["operation"],
                    user.id,
                    entry.entry_id,
                    product,
                    getattr(coordinator, "virtual", False),
                )
                check()
                if (
                    hass.data.get(DATA_KEY) is not owner
                    or connection.user is not user
                    or not user.is_admin
                    or _board_read_stamp(hass, entry) != stamp
                    or not is_current_target(
                        lambda: _loaded_board(hass, entry.entry_id), entry, coordinator, product
                    )
                    or not _can_observe_board(hass, *board)
                ):
                    raise LibraryError("unauthorized")
            except Exception:
                connection.send_error(
                    msg["id"], "original_unavailable", "Cannot verify this publication."
                )
                return
            connection.send_result(
                msg["id"],
                {"operation": msg["operation"], "entry_id": entry.entry_id, "state": state},
            )
            return
        connection.send_result(msg["id"], _snapshot(board[1]))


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
    """Send one immutable logical snapshot to one loaded entry, never retry."""
    note = msg.get("product") == "Note"
    if note and msg.get("entry_id") == NOTE_HISTORY_TARGET:
        from .activity import begin_request, end_request
        from .note_playground_websocket import note_send

        activity_tokens = begin_request(connection, msg)
        try:
            await note_send(hass, connection, msg)
        finally:
            end_request(activity_tokens)
        return
    entry_id = msg.get("entry_id")
    if "quiet_override" in msg and type(msg["quiet_override"]) is not bool:
        connection.send_error(msg["id"], "invalid_request", "Invalid board send request.")
        return
    fields = _FIELDS | {"operation"} | ({"product"} if note else set())
    if set(msg) - fields or type(entry_id) is not str or not 1 <= len(entry_id) <= 128:
        connection.send_error(msg["id"], "invalid_request", "Invalid board send request.")
        return
    try:
        message = (NoteMessage if note else LogicalMessage).from_json(msg.get("message"))
    except MessageFormatError:
        connection.send_error(msg["id"], "invalid_message", "A complete logical board is required.")
        return
    board = _request_board(hass, connection, msg)
    if board is None:
        return
    entry, coordinator = board
    from .board_settings_host import board_visible

    if not board_visible(hass, entry_id):
        connection.send_error(msg["id"], "target_unavailable", "This board is hidden.")
        return
    options = {key: msg[key] for key in _OPTIONS if key in msg}
    admitted_user = connection.user
    from .activity import begin_request, end_request
    from .publication_events import begin, end

    event_attempt, event_token = None, None
    activity_tokens = None
    try:
        from .computer_host import execution_guard

        computer_check = execution_guard(hass, connection, "publishing")
        from .transition_options import validate_note_transition, validate_transition

        (validate_note_transition if note else validate_transition)(**options)
        activity_tokens = begin_request(connection, msg)
        event_attempt, event_token = begin(coordinator)
        from .native_publication import publish_native_frame

        def authorize():
            computer_check()
            if (
                connection.user is not admitted_user
                or admitted_user is None
                or not admitted_user.is_admin
            ):
                raise LibraryError("unauthorized")

        result = await publish_native_frame(
            hass,
            entry_id,
            entry,
            coordinator,
            message,
            product="Note" if note else "Flagship",
            lookup=lambda: _loaded_board(hass, entry_id),
            authorize=authorize,
            actor=getattr(admitted_user, "id", None),
            operation=msg.get("operation"),
            options=options,
            quiet_override=msg.get("quiet_override", False),
            direct_note_only=note,
        )
    except LibraryError as error:
        if event_attempt is not None:
            event_attempt.failure(error)
        connection.send_error(
            msg["id"],
            error.code,
            "Publication was blocked by scheduling policy. Review before continuing.",
        )
        return
    except LocalApiError as error:
        if event_attempt is not None:
            event_attempt.failure(error)
        connection.send_error(
            msg["id"], error.code, "Board send was not confirmed. Do not retry automatically."
        )
        return
    except asyncio.CancelledError as error:
        if event_attempt is not None:
            event_attempt.failure(error)
        # Unload cancels the coordinator's child operation, not necessarily this
        # responder. Preserve actual responder cancellation; otherwise report the
        # conservative outcome without claiming cancellation prevented delivery.
        if asyncio.current_task().cancelling():
            raise
        connection.send_error(
            msg["id"], str(coordinator.publish_status), "Board send was interrupted."
        )
        return
    except Exception as error:
        if event_attempt is not None:
            event_attempt.failure(error)
        # Never hand private exception text/locals to HA's generic WS logger.
        connection.send_error(
            msg["id"], "send_failed", "Board send failed. Delivery may be uncertain."
        )
        return
    finally:
        if event_token is not None:
            end(event_token)
        if activity_tokens is not None:
            end_request(activity_tokens)
    if connection.user is not admitted_user or admitted_user is None or not admitted_user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Administrator access is required.")
        return
    if (
        hass.config_entries.async_get_entry(entry_id) is not entry
        or getattr(entry, "runtime_data", None) is not coordinator
        or coordinator.closed
        or entry.state is not ConfigEntryState.LOADED
    ):
        connection.send_error(
            msg["id"], "delivery_uncertain", "Board connection changed during send."
        )
        return
    connection.send_result(
        msg["id"],
        {
            "publish_status": result.board_status.value,
            "operation": msg["operation"],
            **({"virtual": True} if getattr(coordinator, "virtual", False) else {}),
        },
    )
