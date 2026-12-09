"""Rotation-only folder changes under the existing connected transaction owner."""

from dataclasses import replace

from . import rotation_records as records
from .domain.connected_access import Resource
from .domain.library import LibraryError
from .domain.library_names import comparison_key
from .domain.saved_rotation import ROOT_ID


class RotationCategories:
    def __init__(self, owner):
        self.owner, self.records = owner, owner.records

    def row(self, identity):
        row = self.records.connection.execute(
            "SELECT name,parent_id,revision FROM rotation_categories WHERE id=?", (identity,)
        ).fetchone()
        if row is None:
            raise LibraryError("unknown_rotation_category")
        return row

    def admit(self, command, args):
        action = "CreateCategory" if command == "rotation_add_category" else "ManageCategories"
        self.owner.require(action, Resource("SharedSettings"))
        identity = args["identity"]
        if identity == ROOT_ID:
            raise LibraryError("protected_name")
        if command == "rotation_add_category":
            if self.records.identity_exists(identity) or identity in self.owner.catalog._ranks:
                raise LibraryError("identity_collision")
        else:
            previous = self.row(identity)
            if previous[2] != args["revision"]:
                raise LibraryError("stale_revision")
        if command == "rotation_delete_category":
            self.check_reparented_children(identity, previous[1])
            for (rotation_id,) in self.records.connection.execute(
                "SELECT id FROM rotations WHERE category_id=?", (identity,)
            ):
                value = records.read(self.records, rotation_id, product=None)
                # Folder removal cannot give an administrator edit rights to
                # another user's private definitions, including those in Trash.
                self.owner.require(
                    "Recategorize",
                    Resource(
                        "LibraryItem", self.owner.context.owner(value.owner_group), value.private
                    ),
                )
            return self.owner.warning
        parent, visited = args["parent"], {identity}
        if parent != ROOT_ID and (command == "rotation_add_category" or parent != previous[1]):
            raise LibraryError("invalid_category_tree")
        while parent is not None:
            if parent in visited:
                raise LibraryError("invalid_category_tree")
            visited.add(parent)
            parent = self.row(parent)[1]
        self.check_name(identity, args["name"], args["parent"])
        return self.owner.warning

    def check_name(self, identity, name, parent):
        if self.records.connection.execute(
            "SELECT 1 FROM rotation_categories WHERE id!=? AND parent_id=? AND name_key=? LIMIT 1",
            (identity, parent, comparison_key(name).encode("utf-8")),
        ).fetchone():
            raise LibraryError("duplicate_category")

    def check_reparented_children(self, identity, parent):
        for child, name in self.records.connection.execute(
            "SELECT id,name FROM rotation_categories WHERE parent_id=?", (identity,)
        ):
            self.check_name(child, name, parent)

    def execute(self, command, args):
        identity, connection = args["identity"], self.records.connection
        if command == "rotation_add_category":
            connection.execute(
                "INSERT INTO rotation_categories VALUES(?,?,?,?,1)",
                (
                    identity,
                    args["name"],
                    comparison_key(args["name"]).encode("utf-8"),
                    args["parent"],
                ),
            )
        elif command == "rotation_update_category":
            connection.execute(
                "UPDATE rotation_categories SET name=?,name_key=?,parent_id=?,revision=revision+1 WHERE id=?",
                (
                    args["name"],
                    comparison_key(args["name"]).encode("utf-8"),
                    args["parent"],
                    identity,
                ),
            )
        else:
            _, parent, revision = self.row(identity)
            for (rotation_id,) in connection.execute(
                "SELECT id FROM rotations WHERE category_id=?", (identity,)
            ).fetchall():
                value = records.read(self.records, rotation_id, product=None)
                creator, lineage = connection.execute(
                    "SELECT creator,lineage FROM rotations WHERE id=?", (rotation_id,)
                ).fetchone()
                records.write(
                    self.records,
                    replace(value, category_id=parent, revision=value.revision + 1),
                    creator=creator,
                    lineage=lineage,
                )
            connection.execute(
                "UPDATE rotation_categories SET parent_id=?,revision=revision+1 WHERE parent_id=?",
                (parent, identity),
            )
            connection.execute("DELETE FROM rotation_categories WHERE id=?", (identity,))
            connection.execute("INSERT INTO markers VALUES(?,?)", (identity, revision))
        self.records.changed = True
        return 1
