"""Rotation admission through the existing connected role, transaction and receipt owner."""

from dataclasses import replace
from uuid import uuid4

from . import library_wire as wire
from . import rotation_records as records
from .domain import rotation_json
from .domain.connected_access import Resource
from .domain.connected_ownership import Ownership
from .domain.hashtags import HashtagSet
from .domain.library import LibraryError, _identity
from .domain.library_names import comparison_key, normalize_name, recovery_name
from .domain.rotation_sources import is_blank_source
from .domain.rotations import can_include_source, is_eligible_source
from .domain.saved_rotation import SavedRotation


def arguments(command, value, *, product="Flagship"):
    try:
        if command == "rotation_save":
            wire.fields(
                value,
                {"identity", "revision", "name", "category_id", "definition"},
                {"tags", "private"},
            )
            if "private" in value and type(value["private"]) is not bool:
                raise LibraryError("invalid_rotation")
            return dict(
                identity=_identity(value["identity"]),
                revision=wire.counter(value["revision"]),
                name=normalize_name(value["name"]),
                category_id=_identity(value["category_id"]),
                definition=rotation_json.from_data(value["definition"], product=product),
                tags=HashtagSet(value["tags"]) if "tags" in value else None,
                private=value.get("private", False),
            )
        if command in {
            "rotation_purge_selected",
            "rotation_restore_selected",
            "rotation_delete_selected",
        }:
            wire.fields(value, {"targets"})
            targets = value["targets"]
            if type(targets) is not list or not 1 <= len(targets) <= 64:
                raise LibraryError("invalid_rotation")
            rows = tuple(
                arguments(command.removesuffix("_selected"), target, product=product)
                for target in targets
            )
            if len({row["identity"] for row in rows}) != len(rows):
                raise LibraryError("invalid_rotation")
            return {"targets": rows}
        if command == "rotation_move":
            wire.fields(value, {"identity", "revision", "category_id"})
            return dict(
                identity=_identity(value["identity"]),
                revision=wire.counter(value["revision"], positive=True),
                category_id=_identity(value["category_id"]),
            )
        if command in {"rotation_delete", "rotation_restore", "rotation_purge"}:
            wire.fields(value, {"identity", "revision"})
            return dict(
                identity=_identity(value["identity"]),
                revision=wire.counter(value["revision"], positive=True),
            )
        if command == "rotation_set_tags":
            wire.fields(value, {"identity", "revision", "tags"})
            return dict(
                identity=_identity(value["identity"]),
                revision=wire.counter(value["revision"], positive=True),
                tags=HashtagSet(value["tags"]),
            )
        if command == "rotation_delete_category":
            wire.fields(value, {"identity", "revision"})
            return dict(
                identity=_identity(value["identity"]),
                revision=wire.counter(value["revision"], positive=True),
            )
        if command in {"rotation_add_category", "rotation_update_category"}:
            required = {"identity", "name", "parent"}
            if command == "rotation_update_category":
                required.add("revision")
            wire.fields(value, required)
            return dict(
                identity=_identity(value["identity"]),
                name=normalize_name(value["name"]),
                parent=_identity(value["parent"]),
                **(
                    {"revision": wire.counter(value["revision"], positive=True)}
                    if "revision" in required
                    else {}
                ),
            )
    except ValueError, TypeError, KeyError, RecursionError:
        raise LibraryError("invalid_rotation") from None
    raise LibraryError("invalid_operation")


class RotationCommands:
    def __init__(self, owner):
        self.owner, self.catalog, self.records, self.access = (
            owner,
            owner.catalog,
            owner.records,
            owner.context,
        )

    def previous(self, identity):
        exists = self.records.connection.execute(
            "SELECT 1 FROM rotations WHERE id=?", (identity,)
        ).fetchone()
        return (
            records.read(self.records, identity, product=self.records.product_scope)
            if exists
            else None
        )

    def admit(self, command, args):
        if command == "rotation_save" and args["definition"].product != self.records.product_scope:
            raise LibraryError("invalid_rotation")
        if command in {
            "rotation_purge_selected",
            "rotation_restore_selected",
            "rotation_delete_selected",
        }:
            for target in args["targets"]:
                self.admit(command.removesuffix("_selected"), target)
            return self.owner.warning
        if command in {
            "rotation_add_category",
            "rotation_update_category",
            "rotation_delete_category",
        }:
            from .rotation_categories import RotationCategories

            return RotationCategories(self.owner).admit(command, args)
        previous = self.previous(args["identity"])
        if previous is None:
            if command != "rotation_save" or args["revision"] != 0:
                raise LibraryError("unknown_rotation")
            if (
                self.records.identity_exists(args["identity"])
                or args["identity"] in self.catalog._ranks
            ):
                raise LibraryError("identity_collision")
            self.owner.require("Create", Resource("LibraryItem", self.access.principal.group))
        else:
            action = {
                "rotation_delete": "Delete",
                "rotation_restore": "Restore",
                "rotation_purge": "Purge",
            }.get(command, "Overwrite")
            self.owner.require(
                action,
                Resource(
                    "LibraryItem",
                    self.access.owner(previous.owner_group),
                    previous.private,
                    previous.deleted,
                ),
            )
            if previous.revision != args["revision"]:
                raise LibraryError("stale_revision")
        if command in {"rotation_delete", "rotation_restore", "rotation_purge"}:
            return self.owner.warning
        if command == "rotation_set_tags":
            return self.owner.warning
        if command == "rotation_move":
            # This changes only a category. Pruned retained definitions remain
            # movable; new saves and actual execution still enforce the minimum.
            self.category(args["category_id"])
            owner = self.access.owner(previous.owner_group)
            if self.source_privacy(previous.definition, owner) and not previous.private:
                raise LibraryError("connected_unauthorized")
            return self.owner.warning
        metadata_only = (
            previous is not None
            and not previous.deleted
            and (
                args.get("name") != previous.name or args.get("category_id") != previous.category_id
            )
            and args.get("definition") == previous.definition
            and args.get("private") == previous.private
            and (args.get("tags") is None or args["tags"] == previous.tags)
        )
        # Existing retained definitions may be renamed/recategorized without
        # admitting new content or making an undersized rotation executable.
        if command != "rotation_save" or (
            not args["definition"].has_required_occurrences and not metadata_only
        ):
            raise LibraryError("empty_rotation")
        self.category(args["category_id"])
        target_owner = (
            self.access.owner(previous.owner_group) if previous else self.access.principal.group
        )
        self.name_available(args["name"], args["identity"], target_owner, previous)
        private = (
            self.source_privacy(args["definition"], target_owner)
            or args["private"]
            or bool(previous and previous.private)
        )
        if private and target_owner is None:
            raise LibraryError("connected_unauthorized")
        return self.owner.warning

    def category(self, identity):
        if (
            self.records.connection.execute(
                "SELECT 1 FROM rotation_categories WHERE id=?", (identity,)
            ).fetchone()
            is None
        ):
            raise LibraryError("unknown_rotation_category")

    def name_available(self, name, identity, owner, previous):
        key = comparison_key(name)
        if previous and comparison_key(previous.name) == key:
            return
        groups = self.access.owners(owner)
        if self.records.connection.execute(
            "SELECT 1 FROM rotations WHERE deleted=0 AND id!=? AND name_key=? AND ("
            + " OR ".join("owner_group IS ?" for _ in groups)
            + ") LIMIT 1",
            (identity, key.encode("utf-8"), *groups),
        ).fetchone():
            raise LibraryError("duplicate_name")

    def source_privacy(self, definition, target_owner):
        private = False
        for board in dict.fromkeys(entry.board_id for entry in definition.entries):
            if not is_eligible_source(board):
                raise LibraryError("unavailable_rotation_source")
            if is_blank_source(board):
                continue
            identity = str(board)
            if identity in self.catalog._ranks:
                if definition.product != "Flagship":
                    raise LibraryError("unavailable_rotation_source")
                state = self.catalog.get(identity)
                if state.purged or (state.hidden and state.replacement_id is None):
                    raise LibraryError("unavailable_rotation_source")
                # A saved replacement shadows its immutable public original;
                # that association is not deletion of an existing source.
                self.owner.require("View", Resource("CatalogOriginal", catalog_asset=identity))
                continue
            ownership = self._source_ownership(identity, definition.product)
            if (
                not self.access.principal.controller
                and not can_include_source(self.access.principal.group, ownership)
            ) or not can_include_source(target_owner, ownership):
                raise LibraryError("connected_unauthorized")
            private |= ownership.private
        return private

    def _source_ownership(self, identity, product):
        if product == "Note":
            if not self.records.products:
                raise LibraryError("unavailable_rotation_source")
            # An execution-ledger write can examine rotations for either product.
            # Fence the membership read by identity, product, lifecycle and role.
            row = self.records.connection.execute(
                "SELECT i.trashed,o.owner_group,o.creator_computer,o.private,o.lineage "
                "FROM main.items i JOIN main.item_ownership o ON o.id=i.id "
                "WHERE i.id=? AND i.device_type='Note'",
                (identity,),
            ).fetchone()
            if row is None or row[0]:
                raise LibraryError("unavailable_rotation_source")
            ownership = Ownership(self.access.owner(row[1]), row[2], bool(row[3]), row[4])
            self.owner.require(
                "View", Resource("LibraryItem", ownership.owner_group, ownership.private)
            )
            return ownership
        source = self.owner.item(identity, "View")
        if source.deleted:
            raise LibraryError("unavailable_rotation_source")
        owner, creator, restricted, lineage = self.records.ownership(identity)
        return Ownership(self.access.owner(owner), creator, bool(restricted), lineage)

    def execute(self, command, args):
        if command in {
            "rotation_purge_selected",
            "rotation_restore_selected",
            "rotation_delete_selected",
        }:
            for target in args["targets"]:
                self.execute(command.removesuffix("_selected"), target)
            return len(args["targets"])
        if command in {
            "rotation_add_category",
            "rotation_update_category",
            "rotation_delete_category",
        }:
            from .rotation_categories import RotationCategories

            return RotationCategories(self.owner).execute(command, args)
        previous = self.previous(args["identity"])
        if command == "rotation_move":
            return records.move_category(self.records, previous, args["category_id"])
        if command == "rotation_purge":
            from .attribution_store import retire_purged_record

            self.records.connection.execute("DELETE FROM rotations WHERE id=?", (previous.id,))
            self.records.connection.execute(
                "INSERT INTO markers VALUES(?,?)", (previous.id, previous.revision)
            )
            retire_purged_record(
                self.records.connection, previous.id, previous.revision, rotation=True
            )
            self.records.changed = True
            return previous.revision
        if command == "rotation_set_tags":
            value = replace(previous, tags=args["tags"], revision=previous.revision + 1)
        elif command == "rotation_delete":
            value = replace(
                previous,
                deleted=True,
                deleted_utc=self.owner.commands._timestamp(),
                revision=previous.revision + 1,
            )
        elif command == "rotation_restore":
            groups = self.access.owners(self.access.owner(previous.owner_group))
            clause = "deleted=0 AND (" + " OR ".join("owner_group IS ?" for _ in groups) + ")"

            def occupied(key):
                return (
                    self.records.connection.execute(
                        "SELECT 1 FROM rotations WHERE " + clause + " AND name_key=? LIMIT 1",
                        (*groups, key.encode("utf-8")),
                    ).fetchone()
                    is not None
                )

            # A namespace count bounds collision recovery; an available original
            # name needs only its indexed occupancy proof in this transaction.
            name = previous.name
            if occupied(comparison_key(name)):
                count = self.records.connection.execute(
                    "SELECT COUNT(*) FROM rotations WHERE " + clause, groups
                ).fetchone()[0]
                name = recovery_name(name, occupied, count)
            value = replace(
                previous,
                name=name,
                deleted=False,
                deleted_utc=None,
                revision=previous.revision + 1,
            )
        else:
            owner = previous.owner_group if previous else self.access.principal.group
            private = (
                self.source_privacy(args["definition"], self.access.owner(owner))
                or args["private"]
                or bool(previous and previous.private)
            )
            value = SavedRotation(
                args["identity"],
                args["name"],
                args["definition"],
                args["category_id"],
                previous.tags
                if previous
                else args["tags"]
                if args["tags"] is not None
                else HashtagSet(),
                private,
                owner,
                args["revision"] + 1,
                previous.created_utc if previous else self.owner.commands._timestamp(),
            )
        if command in {"rotation_delete", "rotation_restore"}:
            return records.write_lifecycle(self.records, previous, value)
        if previous:
            creator, lineage = self.records.connection.execute(
                "SELECT creator,lineage FROM rotations WHERE id=?", (previous.id,)
            ).fetchone()
        else:
            creator, lineage = self.access.actor.client, value.id
        if len(value.to_json().encode("utf-8")) > 240 * 1024:
            raise LibraryError("rotation_too_large")
        if (
            command == "rotation_save"
            and previous
            and rotation_json.to_json(previous.definition)
            != rotation_json.to_json(value.definition)
        ):
            # The recovery copy and replacement belong to the existing receipt
            # transaction; rollback and original replay cover them together.
            archived = replace(
                previous,
                id=str(uuid4()),
                revision=1,
                deleted=True,
                deleted_utc=self.owner.commands._timestamp(),
            )
            records.write(self.records, archived, creator=creator, lineage=lineage)
            saved = records.write(self.records, value, creator=creator, lineage=lineage)
            return saved, archived
        return records.write(self.records, value, creator=creator, lineage=lineage)
