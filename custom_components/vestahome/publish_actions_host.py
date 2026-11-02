"""HA registry/service adapter; selection and last outcome belong to native entries."""

from uuid import uuid4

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


class PublishActionsHost:
    def __init__(self, hass, registry, make_context):
        self.hass, self.registry, self.make_context = hass, registry, make_context
        self.dispatcher = ActionDispatcher(self.invoke, self.outcome)
        self.remove_listener = None
        self.volatile_outcomes = {}

    def physical_entries(self):
        from .const import CONF_PLAYGROUND, DOMAIN

        return [
            entry
            for entry in self.hass.config_entries.async_entries(DOMAIN)
            if entry.data.get(CONF_PLAYGROUND) is not True
        ]

    def entry(self, entry_id):
        return next(
            (entry for entry in self.physical_entries() if entry.entry_id == entry_id), None
        )

    def snapshot(self):
        configured = {entry.entry_id for entry in self.physical_entries()}
        self.volatile_outcomes = {
            key: value for key, value in self.volatile_outcomes.items() if key in configured
        }
        catalog = discover(self.registry, self.hass.states)
        boards = []
        for entry in self.physical_entries():
            value = selection(entry.options.get(OPTION))
            available = False
            if value is not None:
                try:
                    resolve(self.registry, self.hass.states, value)
                    available = True
                except PublishActionError:
                    pass
            result = self.volatile_outcomes.get(entry.entry_id, entry.options.get(OUTCOME))
            status = result.get("status") if type(result) is dict else "idle"
            if (
                status == "pending"
                and result.get("publication_id") not in self.dispatcher.publications
            ):
                status = "uncertain"
            boards.append(
                dict(
                    entry_id=entry.entry_id,
                    name=entry.title[:256],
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
        current = entry.options.get(OPTION)
        if type(expected) is not str or expected != baseline(current):
            raise PublishActionError("stale_publish_action")
        selected = selection(value)
        if selected is not None:
            entity = resolve(self.registry, self.hass.states, selected)
            selected = selection({**selected, "entity_id": entity})
        admission()
        if (
            self.entry(entry_id) is not entry
            or self.dispatcher.closed
            or entry.options.get(OPTION) != current
        ):
            raise PublishActionError("stale_publish_action")
        options = dict(entry.options)
        if selected is None:
            options.pop(OPTION, None)
        else:
            options[OPTION] = selected
        self.hass.config_entries.async_update_entry(entry, options=options)
        return self.snapshot()

    def capture(self, entry_id, publication_id=None):
        from .attribution_store import PUBLICATION_ACTOR
        from .publication_author import ASSISTANT_ACTOR

        entry = self.entry(entry_id)
        if entry is None:
            return None
        try:
            selected = selection(entry.options.get(OPTION))
        except PublishActionError:
            selected = {"invalid": True}
        rotation = ROTATION_ACTION_METADATA.get()
        identity = PublicationIdentity(
            entry_id,
            PUBLICATION_ACTOR.get() or ASSISTANT_ACTOR,
            publication_id or str(uuid4()),
            *(rotation or (None, None, None)),
            physical_board_id=entry.data.get("board_id"),
        )
        return identity, selected, self.dispatcher.originated()

    def acknowledged(self, captured):
        if captured is None:
            return
        identity, selected, originated = captured
        context = self.make_context()
        self.dispatcher.acknowledged(identity, selected, context, originated=originated)

    def outcome(self, identity, status):
        entry = self.entry(identity.board_id)
        if entry is None:
            return
        previous = self.volatile_outcomes.get(entry.entry_id, entry.options.get(OUTCOME))
        if status not in ("pending", "capacity") and (
            type(previous) is not dict or previous.get("publication_id") != identity.publication_id
        ):
            return
        options = dict(entry.options)
        options[OUTCOME] = dict(version=1, publication_id=identity.publication_id, status=status)
        self.volatile_outcomes[entry.entry_id] = options[OUTCOME]
        try:
            self.hass.config_entries.async_update_entry(entry, options=options)
        except Exception:
            # Native persistence failure is separate from physical delivery.
            self.volatile_outcomes[entry.entry_id] = {**options[OUTCOME], "status": "uncertain"}

    async def invoke(self, identity, selected, context):
        entry = self.entry(identity.board_id)
        if (
            entry is None
            or selection(entry.options.get(OPTION)) != selected
            or self.dispatcher.closed
        ):
            raise PublishActionError("publish_action_changed")
        entity = resolve(self.registry, self.hass.states, selected)
        domain, name = entity.split(".", 1)
        variables = identity.variables()
        if domain == "automation":
            data = dict(entity_id=entity, skip_condition=False, variables=variables)
            await self.hass.services.async_call(
                domain, "trigger", data, blocking=True, context=context
            )
        else:
            # HA registers script services by stable unique_id, not a renamed entity_id.
            service = self.registry.async_get(selected["registry_id"]).unique_id
            from re import fullmatch

            if type(service) is not str or fullmatch(r"[a-z0-9_]{1,128}", service) is None:
                raise PublishActionError("publish_action_unavailable")
            if not self.hass.services.has_service(domain, service):
                raise PublishActionError("publish_action_unavailable")
            await self.hass.services.async_call(
                domain, service, variables, blocking=True, context=context
            )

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
