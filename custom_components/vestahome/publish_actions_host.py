"""HA registry/service adapter; selection and last outcome belong to native entries."""

from contextvars import ContextVar
from uuid import uuid4

from .domain.history import NOTE_HISTORY_TARGET
from .publish_action_dispatch import ROTATION_ACTION_METADATA, ActionDispatcher, PublicationIdentity
from .publish_action_settings import (
    OPTION,
    OUTCOME,
    PublishActionError,
    baseline,
    discover,
    resolve,
    selection,
)

KEY = "vestahome_publish_actions"
_ACTIVITY_REQUEST = ContextVar("vestahome_script_activity_request", default=None)


class PublishActionsHost:
    def __init__(self, hass, registry, make_context):
        self.hass, self.registry, self.make_context = hass, registry, make_context
        self.dispatcher = ActionDispatcher(self.invoke, self.outcome)
        self.remove_listener = None
        self.volatile_outcomes = {}

    def configured_entries(self):
        from .const import DOMAIN

        return list(self.hass.config_entries.async_entries(DOMAIN))

    def entry(self, entry_id):
        if entry_id == NOTE_HISTORY_TARGET:
            from .activity import note_activity_entry

            return note_activity_entry(self.hass)
        return next(
            (entry for entry in self.configured_entries() if entry.entry_id == entry_id), None
        )

    @staticmethod
    def option_keys(entry_id):
        return (
            (f"{OPTION}_note", f"{OUTCOME}_note")
            if entry_id == NOTE_HISTORY_TARGET
            else (OPTION, OUTCOME)
        )

    def snapshot(self):
        from .playground_presentation import board_display_name

        targets = [
            (entry.entry_id, entry, board_display_name(self.hass, entry))
            for entry in self.configured_entries()
        ]
        if (note_entry := self.entry(NOTE_HISTORY_TARGET)) is not None:
            targets.append(
                (
                    NOTE_HISTORY_TARGET,
                    note_entry,
                    board_display_name(self.hass, note_entry, note=True),
                )
            )
        configured = {identity for identity, _, _ in targets}
        self.volatile_outcomes = {
            key: value for key, value in self.volatile_outcomes.items() if key in configured
        }
        catalog = discover(self.registry, self.hass.states)
        boards = []
        for identity, entry, name in targets:
            option, outcome = self.option_keys(identity)
            value = selection(entry.options.get(option))
            available = False
            if value is not None:
                try:
                    resolve(self.registry, self.hass.states, value)
                    available = True
                except PublishActionError:
                    pass
            result = self.volatile_outcomes.get(identity, entry.options.get(outcome))
            status = result.get("status") if type(result) is dict else "idle"
            if (
                status == "pending"
                and result.get("publication_id") not in self.dispatcher.publications
            ):
                status = "uncertain"
            boards.append(
                dict(
                    entry_id=identity,
                    name=name[:256],
                    baseline=baseline(value),
                    selection=value,
                    available=available,
                    outcome=status
                    if status in {"idle", "pending", "completed", "failed", "uncertain", "capacity"}
                    else "uncertain",
                )
            )
        if len(boards) > 256:
            raise PublishActionError("publish_action_board_limit")
        return dict(version=1, boards=boards, actions=catalog)

    def save(self, entry_id, expected, value, admission):
        if self.dispatcher.closed:
            raise PublishActionError("publish_actions_closed")
        entry = self.entry(entry_id)
        if entry is None:
            raise PublishActionError("publish_action_board_unavailable")
        option, _ = self.option_keys(entry_id)
        current = entry.options.get(option)
        if type(expected) is not str or expected != baseline(current):
            raise PublishActionError("stale_publish_action")
        selected = selection(value)
        if selected is not None:
            if not selected["entity_id"].startswith("script."):
                raise PublishActionError("invalid_publish_action")
            entity = resolve(self.registry, self.hass.states, selected)
            selected = selection({**selected, "entity_id": entity})
        admission()
        if (
            self.entry(entry_id) is not entry
            or self.dispatcher.closed
            or entry.options.get(option) != current
        ):
            raise PublishActionError("stale_publish_action")
        options = dict(entry.options)
        if selected is None:
            options.pop(option, None)
        else:
            options[option] = selected
        self.hass.config_entries.async_update_entry(entry, options=options)
        return self.snapshot()

    def capture(self, entry_id, publication_id=None, *, publisher=None):
        from .attribution_store import PUBLICATION_ACTOR
        from .publication_author import ASSISTANT_ACTOR

        entry = self.entry(entry_id)
        if entry is None:
            return None
        try:
            selected = selection(entry.options.get(self.option_keys(entry_id)[0]))
        except PublishActionError:
            selected = {"invalid": True}
        if selected is not None and selected.get("entity_id", "").startswith("automation."):
            # Retained options remain readable/clearable, but never execute automations.
            return None
        rotation = ROTATION_ACTION_METADATA.get()
        identity = PublicationIdentity(
            entry_id,
            publisher or PUBLICATION_ACTOR.get() or ASSISTANT_ACTOR,
            publication_id or str(uuid4()),
            *(rotation or (None, None, None)),
            physical_board_id=entry.data.get("board_id"),
        )
        return identity, selected, self.dispatcher.originated()

    def acknowledged(self, captured):
        if captured is None:
            return
        identity, selected, originated = captured
        from .activity import CONTEXT

        parent = CONTEXT.get()
        # Keep this trusted action root separate from sibling automation runs.
        context = (
            self.make_context(parent_id=parent.id, user_id=getattr(parent, "user_id", None))
            if parent is not None
            else self.make_context()
        )
        token = _ACTIVITY_REQUEST.set({"context": context})
        try:
            self.dispatcher.acknowledged(identity, selected, context, originated=originated)
        finally:
            _ACTIVITY_REQUEST.reset(token)

    def outcome(self, identity, status):
        entry = self.entry(identity.board_id)
        if entry is None:
            return
        _, outcome = self.option_keys(identity.board_id)
        previous = self.volatile_outcomes.get(identity.board_id, entry.options.get(outcome))
        if status not in ("pending", "capacity") and (
            type(previous) is not dict or previous.get("publication_id") != identity.publication_id
        ):
            return
        options = dict(entry.options)
        options[outcome] = dict(version=1, publication_id=identity.publication_id, status=status)
        self.volatile_outcomes[identity.board_id] = options[outcome]
        from .activity import emit, publication_source

        kind = {
            "completed": "script_requested",
            "failed": "script_failed",
            "uncertain": "script_uncertain",
            "capacity": "script_capacity",
        }.get(status)
        if kind:
            details = _ACTIVITY_REQUEST.get() or {}
            emit(
                self.hass,
                identity.board_id,
                kind,
                source=publication_source(),
                context=details.get("run_context", details.get("context")),
                script_entity_id=details.get("entity_id"),
                script_name=details.get("name"),
                note=identity.board_id == NOTE_HISTORY_TARGET,
            )
        try:
            self.hass.config_entries.async_update_entry(entry, options=options)
        except Exception:
            # Native persistence failure is separate from physical delivery.
            self.volatile_outcomes[identity.board_id] = {**options[outcome], "status": "uncertain"}

    async def invoke(self, identity, selected, context):
        entry = self.entry(identity.board_id)
        if (
            entry is None
            or selection(entry.options.get(self.option_keys(identity.board_id)[0])) != selected
            or self.dispatcher.closed
        ):
            raise PublishActionError("publish_action_changed")
        entity = resolve(self.registry, self.hass.states, selected)
        if not self.hass.services.has_service("script", "turn_on"):
            raise PublishActionError("publish_action_unavailable")
        details = _ACTIVITY_REQUEST.get()
        remove = None
        if details is not None and details.get("context") is context:
            # Snapshot the resolved invocation, never look up a replacement attachment
            # at outcome time. Metadata/listener failures cannot prevent execution.
            try:
                from .activity import label

                row = self.registry.async_get(entity)
                state = self.hass.states.get(entity)
                details.update(
                    entity_id=entity,
                    name=label(getattr(row, "name", None))
                    or label(getattr(state, "attributes", {}).get("friendly_name"))
                    or entity,
                )

                from homeassistant.core import callback

                @callback
                def started(event):
                    run = event.context
                    if (
                        event.data.get("entity_id") == entity
                        and run is not None
                        and (run.id == context.id or run.parent_id == context.id)
                    ):
                        details["run_context"] = run

                remove = self.hass.bus.async_listen("script_started", started)
            except Exception:
                pass
        # turn_on waits only for HA to start the script, not for its sequence.
        # Resolve the registry identity immediately before starting; never call a
        # renamed entity's old service or allow an automation through this adapter.
        try:
            await self.hass.services.async_call(
                "script",
                "turn_on",
                dict(entity_id=entity, variables=identity.variables()),
                blocking=True,
                context=context,
            )
        finally:
            if remove is not None:
                try:
                    remove()
                except Exception:
                    pass

    async def stop(self, _event=None):
        if self.remove_listener is not None:
            self.remove_listener()
            self.remove_listener = None
        self.volatile_outcomes = {}
        await self.dispatcher.stop()


def setup_publish_actions(hass):
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP
    from homeassistant.core import Context, callback
    from homeassistant.helpers import entity_registry

    current = hass.data.get(KEY)
    if current is not None and not current.dispatcher.closed:
        return current
    owner = PublishActionsHost(hass, entity_registry.async_get(hass), Context)
    hass.data[KEY] = owner

    @callback
    def observe(event):
        owner.dispatcher.observe(event)

    owner.remove_listener = hass.bus.async_listen("*", observe)
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, owner.stop)
    from .publish_action_service import setup_action_publication

    setup_action_publication(hass, owner)
    return owner
