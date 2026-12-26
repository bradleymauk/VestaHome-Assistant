"""Rotation admission through the existing connected role, transaction and receipt owner."""

from dataclasses import replace
from uuid import UUID, uuid4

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

LIFECYCLE = frozenset({"rotation_purge", "rotation_restore", "rotation_delete"})
SELECTIONS = frozenset(f"{command}_selected" for command in LIFECYCLE)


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
        if command in SELECTIONS:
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
        if command == "rotation_rename":
            wire.fields(value, {"identity", "revision", "name"}, {"category_id"})
            return dict(
                identity=_identity(value["identity"]),
                revision=wire.counter(value["revision"], positive=True),
                name=normalize_name(value["name"]),
                **(
                    {"category_id": _identity(value["category_id"])}
                    if "category_id" in value
                    else {}
                ),
            )
        if command == "rotation_move":
            wire.fields(value, {"identity", "revision", "category_id"})
            return dict(
                identity=_identity(value["identity"]),
                revision=wire.counter(value["revision"], positive=True),
                category_id=_identity(value["category_id"]),
            )
        if command in LIFECYCLE or command == "rotation_delete_category":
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
        self._review = None

    def admit_target(self, command, identity, expected_revision, row):
        if row is None:
            if command != "rotation_save" or expected_revision != 0:
                raise LibraryError("unknown_rotation")
            if self.records.identity_exists(identity) or identity in self.catalog._ranks:
                raise LibraryError("identity_collision")
            self.owner.require("Create", Resource("LibraryItem", self.access.principal.group))
            return
        product, owner, private, deleted, revision, _name_key = row
        if product != self.records.product_scope:
            raise LibraryError("unknown_rotation")
        action = {
            "rotation_delete": "Delete",
            "rotation_restore": "Restore",
            "rotation_purge": "Purge",
        }.get(command, "Overwrite")
        self.owner.require(
            action, Resource("LibraryItem", self.access.owner(owner), bool(private), bool(deleted))
        )
        if revision != expected_revision:
            raise LibraryError("stale_revision")

    def admit(self, command, args):
        self._review = None
        if command in SELECTIONS or command in LIFECYCLE or command == "rotation_set_tags":
            targets = args["targets"] if command in SELECTIONS else (args,)
            marks = ",".join("?" for _ in targets)
            rows = {
                identity: fields
                for identity, *fields in self.records.connection.execute(
                    "SELECT id,product,owner_group,private,deleted,revision,name_key "
                    f"FROM rotations WHERE id IN ({marks})",
                    tuple(target["identity"] for target in targets),
                )
            }
            for target in targets:
                identity = target["identity"]
                self.admit_target(
                    command.removesuffix("_selected"),
                    identity,
                    target["revision"],
                    rows.get(identity),
                )
            return self.owner.warning

        if command == "rotation_save":
            previous, private = self._review_save(args)
        elif command in {"rotation_move", "rotation_rename"}:
            previous = self._review_metadata(command, args)
            private = previous.private
        else:
            raise LibraryError("invalid_operation")
        proof = (self.records.connection.total_changes, command, dict(args))
        self._review = (proof, previous, private)
        return self.owner.warning

    def _review_metadata(self, command, args):
        identity = args["identity"]
        # Keep tag slots and keys so the normal corruption checks still run.
        rows = self.records.connection.execute(
            f"SELECT {records.METADATA_COLUMNS},t.tag_key,t.display,t.slot FROM rotations r "
            "LEFT JOIN rotation_tag_keys t ON t.rotation_id=r.id WHERE r.id=? AND r.product=?",
            (identity, self.records.product_scope),
        ).fetchall()
        if not rows:
            raise LibraryError("unknown_rotation")
        fields = rows[0]
        row = tuple(fields[i] for i in (8, 3, 4, 7, 2, 12))
        self.admit_target(command, identity, args["revision"], row)
        tags = records.checked_tags(
            [value[13:] for value in rows] if fields[13] is not None else []
        )
        reviewed = records.decode_metadata(fields[:13], tags)
        # Content and source-index edits invalidate the metadata proof together.
        if "category_id" in args:
            self.category(args["category_id"])
        product, group, private, _, _, name_key = row
        owner = self.access.owner(group)
        if command == "rotation_rename":
            self.name_available(args["name"], identity, owner, name_key)
        sources = self.records.connection.execute(
            "SELECT DISTINCT source_id FROM rotation_sources WHERE rotation_id=?", (identity,)
        )
        if (
            self.sources_private((UUID(source) for (source,) in sources), product, owner)
            and not private
        ):
            raise LibraryError("connected_unauthorized")
        return reviewed

    def _review_save(self, args):
        if args["definition"].product != self.records.product_scope:
            raise LibraryError("invalid_rotation")
        identity = args["identity"]
        row = self.records.connection.execute(
            "SELECT product,owner_group,private,deleted,revision,name_key FROM rotations WHERE id=?",
            (identity,),
        ).fetchone()
        self.admit_target("rotation_save", identity, args["revision"], row)
        previous = (
            records.read(self.records, identity, product=self.records.product_scope)
            if row is not None
            else None
        )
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
        if not args["definition"].has_required_occurrences and not metadata_only:
            raise LibraryError("empty_rotation")
        self.category(args["category_id"])
        target_owner = (
            self.access.owner(previous.owner_group) if previous else self.access.principal.group
        )
        self.name_available(args["name"], identity, target_owner, row[5] if row else None)
        private = (
            self.source_privacy(args["definition"], target_owner)
            or args["private"]
            or bool(previous and previous.private)
        )
        if private and target_owner is None:
            raise LibraryError("connected_unauthorized")
        return previous, private

    def category(self, identity):
        if (
            self.records.connection.execute(
                "SELECT 1 FROM rotation_categories WHERE id=?", (identity,)
            ).fetchone()
            is None
        ):
            raise LibraryError("unknown_rotation_category")

    def name_available(self, name, identity, owner, previous_key):
        key = comparison_key(name)
        if previous_key == key.encode("utf-8"):
            return
        names = records.ActiveRotationNames(
            self.records.connection, self.records.product_scope, self.access.owners(owner)
        )
        if names.matches(key, excluding=identity):
            raise LibraryError("duplicate_name")

    def source_privacy(self, definition, target_owner):
        return self.sources_private(
            dict.fromkeys(entry.board_id for entry in definition.entries),
            definition.product,
            target_owner,
        )

    def sources_private(self, sources, product, target_owner):
        saved = []
        for board in sources:
            if not is_eligible_source(board):
                raise LibraryError("unavailable_rotation_source")
            if is_blank_source(board):
                continue
            identity = str(board)
            if identity in self.catalog._ranks:
                if product != "Flagship":
                    raise LibraryError("unavailable_rotation_source")
                state = self.catalog.get(identity)
                if state.purged or (state.hidden and state.replacement_id is None):
                    raise LibraryError("unavailable_rotation_source")
                # A saved replacement shadows its immutable public original;
                # that association is not deletion of an existing source.
                self.owner.require("View", Resource("CatalogOriginal", catalog_asset=identity))
                continue
            saved.append(identity)
        private = False
        for ownership in self._source_ownerships(saved, product):
            if (
                not self.access.principal.controller
                and not can_include_source(self.access.principal.group, ownership)
            ) or not can_include_source(target_owner, ownership):
                raise LibraryError("connected_unauthorized")
            private |= ownership.private
        return private

    def _source_ownerships(self, identities, product):
        for source in self.records.active_rotation_sources(identities, product):
            ownership = Ownership(
                self.access.owner(source.owner_group),
                source.creator_computer,
                source.private,
                source.lineage,
            )
            self.owner.require(
                "View", Resource("LibraryItem", ownership.owner_group, ownership.private)
            )
            yield ownership

    def execute(self, command, args):
        if command in {"rotation_save", "rotation_move", "rotation_rename"}:
            # Consume only the exact review made before this transaction's first write.
            review, self._review = self._review, None
            proof = (self.records.connection.total_changes, command, args)
            if review is None or review[0] != proof:
                raise LibraryError("stale_revision")
            _, previous, private = review
            if command == "rotation_save":
                return self._save(args, previous, private)
            return self._edit(command, args, previous)
        targets = args["targets"] if command in SELECTIONS else (args,)
        members = records.read_metadata_batch(
            self.records,
            tuple(target["identity"] for target in targets),
            product=self.records.product_scope,
        )
        for target, member in zip(targets, members, strict=True):
            result = self._edit(command.removesuffix("_selected"), target, member)
        return len(targets) if command in SELECTIONS else result

    def _edit(self, command, args, previous):
        if previous.revision != args["revision"]:
            raise LibraryError("stale_revision")
        if command == "rotation_purge":
            from .attribution_store import retire_purged_record

            removed = self.records.connection.execute(
                "DELETE FROM rotations WHERE id=? AND product=? AND revision=? AND deleted=1",
                (previous.id, previous.product, previous.revision),
            )
            if removed.rowcount != 1:
                raise LibraryError("stale_revision")
            self.records.connection.execute(
                "INSERT INTO markers VALUES(?,?)", (previous.id, previous.revision)
            )
            retire_purged_record(
                self.records.connection, previous.id, previous.revision, rotation=True
            )
            self.records.changed = True
            return previous.revision
        if command in {"rotation_move", "rotation_rename"}:
            value = replace(
                previous,
                name=args.get("name", previous.name),
                category_id=args.get("category_id", previous.category_id),
                revision=args["revision"] + 1,
            )
        elif command == "rotation_set_tags":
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
            names = records.ActiveRotationNames(self.records.connection, previous.product, groups)
            # A namespace count bounds collision recovery; an available original
            # name needs only its indexed occupancy proof in this transaction.
            name = previous.name
            if names.occupied(comparison_key(name)):
                name = recovery_name(name, names.occupied, names.count())
            value = replace(
                previous,
                name=name,
                deleted=False,
                deleted_utc=None,
                revision=previous.revision + 1,
            )
        else:
            raise LibraryError("invalid_library_request")
        return records.write_metadata(self.records, previous, value)

    def _save(self, args, previous, private):
        owner = previous.owner_group if previous else self.access.principal.group
        # Structural equality covers product, timing and every ordered capture.
        # Metadata edits must not archive an identical definition.
        definition = args["definition"]
        if previous and definition == previous.definition:
            if private == previous.private:
                metadata = records.read_metadata(
                    self.records, previous.id, product=self.records.product_scope
                )
                return self._edit("rotation_rename", args, metadata)
            definition = previous.definition
        value = SavedRotation(
            args["identity"],
            args["name"],
            definition,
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
        if previous:
            creator, lineage = self.records.connection.execute(
                "SELECT creator,lineage FROM rotations WHERE id=?", (previous.id,)
            ).fetchone()
        else:
            creator, lineage = self.access.actor.client, value.id
        if len(value.to_json().encode("utf-8")) > records.MUTATION_LIMIT:
            raise LibraryError("rotation_too_large")
        if previous and value.definition is not previous.definition:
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
