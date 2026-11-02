"""Synthetic HA config/registry transport for the actual publish-action settings owner."""

from types import SimpleNamespace

from custom_components.vestahome.publish_actions_host import PublishActionsHost


class ActionReview:
    def __init__(self, native):
        self.native = native
        self.entries = {}
        scripts = [
            SimpleNamespace(
                id="review-script",
                entity_id="script.after_publication",
                unique_id="after_publication",
                disabled_by=None,
                name="After board publication",
                original_name=None,
            ),
            SimpleNamespace(
                id="review-automation",
                entity_id="automation.board_notification",
                unique_id="board_notification",
                disabled_by=None,
                name="Board notification",
                original_name=None,
            ),
        ]
        registry = SimpleNamespace(entities={entry.entity_id: entry for entry in scripts})
        registry.async_get = lambda identity: next(
            (
                entry
                for entry in registry.entities.values()
                if entry.id == identity or entry.entity_id == identity
            ),
            None,
        )
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(
                async_entries=self.configured,
                async_update_entry=lambda entry, options: setattr(entry, "options", dict(options)),
            ),
            states={entry.entity_id: SimpleNamespace(state="off") for entry in scripts},
        )
        self.owner = PublishActionsHost(hass, registry, lambda: None)

    def configured(self, _domain):
        result = []
        for row in self.native.capture():
            entry = self.entries.setdefault(
                row.entry_id, SimpleNamespace(entry_id=row.entry_id, options={})
            )
            entry.title = row.name
            entry.data = {"playground": row.virtual, "board_id": row.board_id}
            result.append(entry)
        return result

    def request(self, value):
        if value["action"] == "read":
            return self.owner.snapshot()
        return self.owner.save(
            value["entry_id"], value["baseline"], value["selection"], lambda: None
        )
