"""Role-checked command admission over the established catalog mutation owner."""

from contextlib import nullcontext
from dataclasses import replace

from .domain._library_names import SAVED_CATEGORY_ID
from .domain.catalog_mutations import CatalogMutations
from .domain.connected_access import (
    COLOR_FIELD,
    Resource,
    supports_board_privacy,
    supports_board_tags,
)
from .domain.library import LibraryError
from .domain.library_names import mutable_board_identity

BOARD_METADATA_EDITS = frozenset({"rename", "move", "edit"})
ITEM_ACTIONS = {
    "overwrite": "Overwrite",
    "rename": "Rename",
    "move": "Recategorize",
    "edit": "Rename",
    "delete": "Delete",
    "restore": "Restore",
    "purge": "Purge",
    "set_privacy": "SetPrivacy",
    "copy": "View",
    "move_to_new_category": "Recategorize",
}
CATALOG_ACTIONS = {
    "replace_original": "Overwrite",
    "hide_original": "Delete",
    "restore_original": "Restore",
    "purge_original": "Purge",
    "move_original": "Recategorize",
    "move_graphic_to_new_category": "Recategorize",
}
BATCH_ACTIONS = {
    "delete_selected": "Delete",
    "restore_selected": "Restore",
    "purge_selected": "Purge",
}


class ConnectedCommands:
    @staticmethod
    def edit_read_scope(catalog, command):
        """Share the exact admitted Board only within its own pre-write transaction."""
        if command in BOARD_METADATA_EDITS:
            return catalog.records.board_mutation_read_scope(edit=True)
        return nullcontext()

    def __init__(self, catalog, context, *, new_id, now):
        self.catalog, self.records, self.context = catalog, catalog.records, context
        self.records.resolve_owner = context.owner
        self.records.owner_scope = context.owners
        self.commands = CatalogMutations(catalog, new_id=new_id, now=now)
        self.warning = False
        self.rotation_category_counts = None

    def require(self, action, resource):
        decision = self.context.decision(action, resource)
        if decision not in {"Allowed", "ConfirmationRequired"}:
            raise LibraryError("connected_unauthorized")
        self.warning |= decision == "ConfirmationRequired"

    def item(self, identity, action, revision=None):
        mutable_board_identity(identity)
        resource, actual_revision = self.records.board_admission(self.catalog, identity)
        if (
            action == "Overwrite"
            and resource.kind == "CatalogOriginal"
            and resource.deleted
            and self.commands.review_original(identity).target_id is not None
        ):
            # A live saved replacement hides its immutable original. Reviewing
            # another replacement still requires the original's warned rights.
            resource = replace(resource, deleted=False)
        self.require(action, resource)
        if revision is not None and actual_revision != revision:
            raise LibraryError("stale_revision")
        if resource.kind == "LibraryItem":
            self.records.name_owner = resource.owner
        return resource

    def view_board(self, identity):
        """Authorize a Board detail using its metadata before any payload read."""
        resource, _metadata = self.view_board_metadata(identity)
        return resource

    def view_board_metadata(self, identity):
        """Authorize a Board metadata record without opening its frame."""
        mutable_board_identity(identity)
        resource, metadata = self.records.board_metadata(self.catalog, identity)
        self.require("View", resource)
        return resource, metadata

    def mutation(self, command):
        """Select once so admission and mutation share one transaction's evidence."""
        if type(command) is str and command.startswith("rotation_"):
            if command in {
                "rotation_add_category",
                "rotation_update_category",
                "rotation_delete_category",
            }:
                from .rotation_categories import RotationCategories

                return RotationCategories(self)
            from .rotation_commands import RotationCommands

            return RotationCommands(self)
        return self

    def admit(self, command, arguments):
        principal = self.context.principal
        self.records.name_owner = principal.group
        if command == "set_tags":
            identity = arguments["identity"]
            resource = self.item(identity, "Overwrite", arguments["revision"])
            if not supports_board_tags(resource):
                raise LibraryError("connected_unauthorized")
        elif command == "create":
            self.require(
                "Create", Resource("LibraryItem", principal.group, arguments.get("private", False))
            )
        elif command in ITEM_ACTIONS:
            resource = self.item(
                arguments["identity"], ITEM_ACTIONS[command], arguments["revision"]
            )
            if resource.kind != "LibraryItem" and command != "copy":
                raise LibraryError("invalid_operation")
            if command == "purge":
                self.warning = True
            if (
                command == "overwrite"
                and arguments.get("transfer_ownership")
                and self._transfers_ownership(resource)
            ):
                self.records.name_owner = principal.group
                row = self.records.item_metadata(arguments["identity"])
                self.commands._free_name(row["name"], product=row["device_type"])
            if command == "edit":
                self.require("Recategorize", resource)
            if command == "move_to_new_category":
                self.require("ManageCategories", Resource("SharedSettings"))
            if command == "set_privacy" and not supports_board_privacy(
                resource, arguments["private"]
            ):
                raise LibraryError("catalog_confirmation_required")
            if command == "copy":
                if principal.controller and resource.private:
                    # A controller copy would be system-owned and therefore public.
                    raise LibraryError("connected_unauthorized")
                private = arguments.get("private", resource.private)
                self.require("Create", Resource("LibraryItem", principal.group, private))
                self.records.name_owner = principal.group
        elif command in CATALOG_ACTIONS:
            identity = (
                arguments["review"].original_id
                if command == "replace_original"
                else arguments["identity"]
            )
            resource = self.item(identity, CATALOG_ACTIONS[command])
            if resource.kind != "CatalogOriginal":
                raise LibraryError("invalid_operation")
            if command == "replace_original" and arguments[
                "review"
            ] != self.commands.review_original(identity):
                raise LibraryError("stale_catalog_review")
            if command == "move_graphic_to_new_category":
                self.require("ManageCategories", Resource("SharedSettings"))
            self.records.name_owner = None
        elif command in BATCH_ACTIONS:
            self._admit_board_batch(command, arguments)
            if command == "purge_selected":
                self.warning = True
        elif command == "add_category":
            self.require("CreateCategory", Resource("SharedSettings"))
        elif command in {
            "rename_category",
            "delete_category",
            "reorder_categories",
            "reorder_items",
        }:
            self.require("ManageCategories", Resource("SharedSettings"))
            self._category_effects(command, arguments)
        else:
            raise LibraryError("invalid_operation")
        return self.warning

    def _admit_board_batch(self, command, arguments):
        identities = self.commands.board_selection(arguments["identities"], arguments["generation"])
        revisions = arguments.get("revisions", (None,) * len(identities))
        with self.records.board_detail_read_scope():
            for identity, expected in zip(identities, revisions, strict=True):
                mutable_board_identity(identity)
                resource, revision = self.records.board_admission(self.catalog, identity)
                self.require(BATCH_ACTIONS[command], resource)
                if expected is not None and expected != revision:
                    raise LibraryError("stale_revision")

    def _category_effects(self, command, arguments):
        if command == "reorder_items":
            for identity in arguments["identities"]:
                self.item(identity, "View")
        if command != "delete_category":
            return
        category = arguments["identity"]
        protected = self.catalog.get(COLOR_FIELD)
        if protected.category_id == category:
            raise LibraryError("protected_name")
        action = "Delete" if arguments.get("disposition") == "delete" else "Recategorize"
        with self.records.shared_category_scope(category):
            identities = [
                row[0]
                for row in self.records.connection.execute(
                    "SELECT id FROM items WHERE category_id=? AND trashed=0 UNION ALL "
                    "SELECT id FROM catalog_overlays WHERE category_id=?",
                    (category, category),
                )
            ]
            for identity in identities:
                self.item(identity, action)

    def execute(self, command, arguments):
        if command == "delete_category":
            with self.records.shared_category_scope(arguments["identity"]):
                return self._execute(command, arguments)
        return self._execute(command, arguments)

    def _execute(self, command, arguments):
        if command in BOARD_METADATA_EDITS:
            return self.commands.edit_saved_metadata(**arguments)
        args = dict(arguments)
        private = args.pop("private", None) if command in {"create", "copy"} else None
        deleting = self._deleting_items(command, args)
        previous = None
        transfer = False
        if command == "overwrite":
            previous = self.records.ownership(args["identity"])
            transfer = args.pop("transfer_ownership", False) and self._transfers_ownership(
                self.records.resource(self.catalog, args["identity"])
            )
        if command == "set_privacy":
            return self.records.set_privacy(**args)
        if command == "copy":
            identity = args.pop("identity")
            args.pop("revision")
            if identity in self.catalog._ranks:
                asset = self.catalog.catalog.asset(identity)
                message, inherited = asset.frame_for(self.records.product_scope), False
            else:
                source = self.records.item(identity)
                message, inherited = source.message, self.records.ownership(source.id)[2]
            private = bool(inherited) if private is None else private
            result = self.commands.create(message=message, **args)
            if identity not in self.catalog._ranks:
                result = replace(result, tags=source.tags)
                self.records.write_item(result)
        elif command in {"delete", "restore", "purge"}:
            resource, metadata = self.records.board_metadata(self.catalog, args["identity"])
            result = self._apply_saved_lifecycle(command, resource, metadata, args["revision"])
        elif command == "restore_original":
            result = self._restore_original(args["identity"], args["revision"], args["generation"])
        else:
            # All members were admitted before the first write. Re-select the
            # target's naming scope for each restore in a mixed ownership batch.
            if command in BATCH_ACTIONS:
                return self._batch(command, args)
            result = getattr(self.commands, command)(**args)
        if command in {"create", "copy"}:
            self.records.assign(
                result, self.context.principal.group, self.context.actor.client, bool(private)
            )
        elif command == "overwrite":
            self.records.assign(result[1], *previous)
            if transfer:
                self.records.transfer(
                    result[0], self.context.principal.group, self.context.actor.client, result[1].id
                )
        elif command == "replace_original":
            current, archive = result
            if archive is None:
                self.records.assign(current, None, None, False)
            else:
                self.records.assign(archive, *self.records.ownership(current.id))
        if command in {"create", "copy", "overwrite", "replace_original"}:
            from .connected_board_savers import record

            current, archive = result if type(result) is tuple else (result, None)
            record(self.records.connection, current, self.context.actor, archive)
        self._record_deleter(deleting)
        return result

    def _transfers_ownership(self, resource):
        return (
            resource.kind == "LibraryItem"
            and resource.catalog_asset is None
            and not resource.private
            and resource.owner is not None
            and resource.owner != self.context.principal.group
        )

    def _deleting_items(self, command, args):
        if command == "delete":
            return (args["identity"],)
        if command == "delete_category" and args.get("disposition") == "delete":
            return tuple(
                row[0]
                for row in self.records.connection.execute(
                    "SELECT id FROM items WHERE category_id=? AND trashed=0", (args["identity"],)
                )
            )
        return ()

    def _record_deleter(self, identities):
        from .connected_board_deletions import record

        record(self.records.connection, identities, self.context.actor)

    def _batch(self, command, args):
        # Reuse validation and ordering (originals first) without bypassing the
        # per-target owner namespace during restore and recovered-name admission.
        selected = self.commands.board_selection(args["identities"], args["generation"])
        if command == "restore_selected":
            selected = tuple(
                sorted(selected, key=lambda identity: identity not in self.catalog._ranks)
            )
        method = {
            "delete_selected": "delete",
            "restore_selected": "restore",
            "purge_selected": "purge",
        }[command]
        if command == "restore_selected":
            with self.commands.restore_name_batch():
                return self._apply_batch(command, selected, method)
        return self._apply_batch(command, selected, method)

    def _apply_batch(self, command, selected, method):
        deleted = []
        for identity in selected:
            # Bound reuse to one target and retire it after every SQL change.
            # Linked/original recovery may write before it finishes reading.
            with self.records.board_mutation_read_scope():
                resource, metadata = self.records.board_metadata(self.catalog, identity)
                if resource.kind == "CatalogOriginal":
                    if command not in {"restore_selected", "delete_selected"}:
                        raise LibraryError("invalid_operation")
                    state = self.catalog.get(identity)
                    if command == "restore_selected" and not state.hidden:
                        raise LibraryError("invalid_lifecycle")
                    original_method = (
                        self._restore_original
                        if command == "restore_selected"
                        else self.commands.hide_original
                    )
                    self.records.name_owner = None
                    original_method(identity, state.revision, self.records.generation)
                else:
                    self._apply_saved_lifecycle(method, resource, metadata, metadata["revision"])
                    if method == "delete":
                        deleted.append(identity)
        self._record_deleter(deleted)
        return len(selected)

    def _restore_item(self, identity, revision):
        item = self.records.item(identity)
        _category, _position, active = self.records.category_state(item.category_id)
        can_manage = (
            self.context.decision("ManageCategories", Resource("SharedSettings")) == "Allowed"
        )
        if not active and not can_manage:
            # Own restore cannot recreate global categories; recover into Saved.
            self.records.write_item(replace(item, category_id=SAVED_CATEGORY_ID))
        return self.commands.restore(identity, revision)

    def _apply_saved_lifecycle(self, command, resource, metadata, revision):
        self.records.name_owner = resource.owner
        if resource.catalog_asset is not None:
            if command == "restore":
                return self._restore_item(metadata["id"], revision)
            return getattr(self.commands, command)(metadata["id"], revision)
        # Admission uses metadata. Revalidate the retained frame inside the
        # write transaction so corrupt content cannot be moved or restored.
        if command != "purge":
            self.records.item(metadata["id"])
        use_saved = (
            command == "restore"
            and self.context.decision("ManageCategories", Resource("SharedSettings")) != "Allowed"
            and not self.records.category_state(metadata["category_id"])[2]
        )
        return self.commands.change_saved_lifecycle(
            command, metadata, revision, use_saved_category=use_saved
        )

    def _restore_original(self, identity, revision, generation):
        state = self.catalog._expected(identity, revision, generation)
        _category, _position, active = self.records.category_state(state.category_id)
        can_manage = (
            self.context.decision("ManageCategories", Resource("SharedSettings")) == "Allowed"
        )
        if not active and not can_manage:
            self.records.connection.execute(
                "UPDATE catalog_overlays SET category_id=? WHERE id=?",
                (SAVED_CATEGORY_ID, identity),
            )
        return self.commands.restore_original(identity, revision, generation)
