"""Transaction-local SQL record mapping; no command admission or HA lifetime."""

from datetime import UTC, datetime

from .domain._library_names import SAVED_CATEGORY_ID
from .domain.library import LibraryCategory, LibraryError, LibraryItem, _identity
from .domain.library_names import (
    MAX_NAME_PROBE_KEYS,
    comparison_key,
    mutable_board_identity,
    normalize_name,
)
from .domain.message import decode_board_frame
from .domain.rotation_sources import BLANK_SOURCE_ID, is_blank_source
from .library_database import LibraryStorageError

ITEM_COLUMNS = "id,name,category_id,payload,captured_utc,rank,revision,trashed,deleted_utc,device_type,deleted_category_name,name_key"
ITEM_DETAIL_COLUMNS = ",".join(f"i.{column}" for column in ITEM_COLUMNS.split(","))
ITEM_METADATA_COLUMNS = ITEM_COLUMNS.replace(",payload,", ",")


def metadata_assignments(previous, value, *, previous_key=None):
    """Keep unchanged indexed columns out of the Board and Rotation SET lists."""
    assignments, parameters = ["revision=?"], [value.revision]
    if value.name != previous.name:
        assignments.append("name=?")
        parameters.append(value.name)
        if previous_key is None:
            previous_key = comparison_key(previous.name).encode("utf-8")
        key = comparison_key(value.name).encode("utf-8")
        if key != previous_key:
            assignments.append("name_key=?")
            parameters.append(key)
    if value.category_id != previous.category_id:
        assignments.append("category_id=?")
        parameters.append(value.category_id)
    return assignments, parameters


def _name_probe_keys(keys):
    if (
        type(keys) not in (tuple, list)
        or not 1 <= len(keys) <= MAX_NAME_PROBE_KEYS
        or any(type(key) is not str for key in keys)
    ):
        raise LibraryError("invalid_operation")
    try:
        return {key.encode("utf-8"): key for key in keys}
    except UnicodeError:
        raise LibraryError("invalid_library_name") from None


def item_metadata_fields(row, *, products=False):
    """Validate projected item metadata; content decoding belongs to full reads."""
    try:
        if normalize_name(row[1]) != row[1] or row[10] != comparison_key(row[1]).encode("utf-8"):
            raise ValueError()
        admitted = ("Flagship", "Note") if products else ("Flagship",)
        if row[4] < 1 or row[5] < 1 or row[6] not in (0, 1) or row[8] not in admitted:
            raise ValueError()
        _timestamp(row[3])
        if row[6]:
            _timestamp(row[7])
            if normalize_name(row[9]) != row[9]:
                raise ValueError()
        elif row[7] is not None or row[9] is not None:
            raise ValueError()
        return dict(
            id=_identity(row[0]),
            name=row[1],
            category_id=_identity(row[2]),
            captured_utc=row[3],
            order=row[4],
            revision=row[5],
            trashed=bool(row[6]),
            deleted_utc=row[7],
            device_type=row[8],
            deleted_category_name=row[9],
        )
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None


def category_metadata_fields(row):
    """Validate the same category projection for full and metadata-only reads."""
    try:
        if normalize_name(row[1]) != row[1] or row[5] != comparison_key(row[1]).encode("utf-8"):
            raise ValueError()
        if row[2] < 1 or row[3] < 0 or row[4] not in (0, 1):
            raise ValueError()
        return LibraryCategory(_identity(row[0]), row[1], row[2]), row[3], bool(row[4])
    except ValueError, TypeError:
        raise LibraryStorageError("invalid_library_store") from None


def _timestamp(value):
    if type(value) is not str or not value.endswith("Z"):
        raise ValueError()
    parsed = datetime.fromisoformat(value)
    canonical = parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")
    seven = value[:-2] + "Z" if len(value.partition(".")[2]) == 8 else ""
    precise = parsed.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    if value != canonical and (not seven or seven != precise):
        raise ValueError()


class LibraryRecords:
    """Indexed primitives used only inside the caller's one explicit transaction."""

    @property
    def reviewed_edit(self):
        """Only a connected single-Board edit can hold pre-write validation evidence."""
        return None

    def __init__(self, connection, generation, *, products=False):
        self.connection, self.generation = connection, generation
        self.products = products
        self.changed = False
        self.rotation_schema = None
        self.source_retirement_schema = "main"
        # Only immutable decoded payloads, scoped to this owned transaction.
        # Every item still rereads and validates its SQL metadata and tags.
        self._decoded_messages = {}

    def identity_exists(self, identity):
        if is_blank_source(identity):
            return True
        return (
            self.connection.execute(
                "SELECT id FROM categories WHERE id=? UNION ALL SELECT id FROM items WHERE id=? "
                "UNION ALL SELECT id FROM markers WHERE id=? UNION ALL SELECT id FROM rotations WHERE id=? UNION ALL SELECT id FROM rotation_categories WHERE id=? LIMIT 1",
                (identity, identity, identity, identity, identity),
            ).fetchone()
            is not None
        )

    def category_state(self, identity):
        row = self.connection.execute(
            "SELECT id,name,revision,position,active,name_key FROM categories WHERE id=?",
            (identity,),
        ).fetchone()
        if row is None:
            raise LibraryError("category_missing")
        return category_metadata_fields(row)

    def category(self, identity):
        category, _, active = self.category_state(identity)
        if not active:
            raise LibraryError("category_missing")
        return category

    def item(self, identity):
        from .domain.hashtags import HashtagSet
        from .library_tag_records import BOARD_TAG_PROJECTION

        row = self.connection.execute(
            f"SELECT {ITEM_DETAIL_COLUMNS}, {BOARD_TAG_PROJECTION} FROM items i WHERE i.id=?",
            (identity,),
        ).fetchone()
        if row is None:
            self._missing_item(identity)
        try:
            fields = self._item_fields(row[:-1])
            self.category_state(row[2])
            tags = HashtagSet.from_json(row[-1])
            return LibraryItem(**fields, tags=tags)
        except ValueError, TypeError:
            raise LibraryStorageError("invalid_library_store") from None

    def item_metadata(self, identity):
        """Read the validated Board identity and lifecycle without its frame or tags."""
        row = self.connection.execute(
            f"SELECT {ITEM_METADATA_COLUMNS} FROM items WHERE id=?", (identity,)
        ).fetchone()
        if row is None:
            self._missing_item(identity)
        metadata = item_metadata_fields(row, products=self.products)
        self.category_state(metadata["category_id"])
        return metadata

    def _missing_item(self, identity):
        gone = self.connection.execute("SELECT 1 FROM markers WHERE id=?", (identity,)).fetchone()
        raise LibraryError("item_gone" if gone else "item_missing")

    def _item_fields(self, row):
        """Shared full payload/metadata admission for point reads and startup scans."""
        metadata = item_metadata_fields(row[:3] + row[4:], products=self.products)
        payload = row[3]
        key = metadata["device_type"], payload
        message = self._decoded_messages.get(key)
        if message is None:
            message = decode_board_frame(*key)
            if len(self._decoded_messages) >= 8:
                self._decoded_messages.pop(next(iter(self._decoded_messages)))
            self._decoded_messages[key] = message
        return dict(metadata, message=message)

    def name_exists(self, key, *, category=False, excluding=None, product="Flagship"):
        parameters = (key.encode("utf-8"), excluding or "")
        if category:
            statement = "SELECT 1 FROM categories WHERE active=1 AND name_key=? AND id!=? LIMIT 1"
        else:
            statement = "SELECT 1 FROM items WHERE trashed=0 AND device_type=? AND name_key=? AND id!=? LIMIT 1"
            parameters = (product, *parameters)
        return self.connection.execute(statement, parameters).fetchone() is not None

    @property
    def name_namespace(self):
        return ()

    def existing_name_keys(self, keys):
        """Probe a bounded candidate block inside the caller's transaction."""
        lookup = _name_probe_keys(keys)
        rows = self.connection.execute(
            "SELECT DISTINCT name_key FROM items WHERE trashed=0 AND device_type='Flagship' AND name_key IN ("
            + ",".join("?" for _ in lookup)
            + ")",
            tuple(lookup),
        ).fetchall()
        return frozenset(lookup[row[0]] for row in rows)

    def namespace_count(self, *, category=False):
        statement = (
            "SELECT count(*) FROM categories WHERE active=1"
            if category
            else "SELECT count(*) FROM items WHERE trashed=0"
        )
        return self.connection.execute(statement).fetchone()[0]

    def new_rank(self):
        return self.connection.execute(
            "UPDATE collection SET next_order=next_order+1 WHERE singleton=1 RETURNING next_order"
        ).fetchone()[0]

    def write_item(self, item):
        mutable_board_identity(item.id)
        from .library_tag_records import write as write_tags

        self.connection.execute(
            "INSERT INTO main.items (id,name,category_id,payload,captured_utc,rank,revision,trashed,deleted_utc,device_type,deleted_category_name,name_key) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "name=excluded.name,category_id=excluded.category_id,payload=excluded.payload,"
            "captured_utc=excluded.captured_utc,rank=excluded.rank,revision=excluded.revision,"
            "trashed=excluded.trashed,deleted_utc=excluded.deleted_utc,device_type=excluded.device_type,"
            "deleted_category_name=excluded.deleted_category_name,name_key=excluded.name_key",
            (
                item.id,
                item.name,
                item.category_id,
                item.message.to_json(),
                item.captured_utc,
                item.order,
                item.revision,
                int(item.trashed),
                item.deleted_utc,
                item.device_type,
                item.deleted_category_name,
                comparison_key(item.name).encode("utf-8"),
            ),
        )
        self.changed = True
        write_tags(self, item.id, item.tags)
        if item.trashed:
            from .rotation_records import remove_source

            remove_source(self, item.id)

    def write_item_lifecycle(self, item, expected_revision):
        """Settle a validated delete or restore without rewriting content or tags."""
        mutable_board_identity(item.id)
        updated = self.connection.execute(
            "UPDATE main.items SET category_id=?,name=?,name_key=?,revision=?,trashed=?,deleted_utc=?,"
            "deleted_category_name=? WHERE id=? AND revision=? AND trashed=?",
            (
                item.category_id,
                item.name,
                comparison_key(item.name).encode("utf-8"),
                item.revision,
                int(item.trashed),
                item.deleted_utc,
                item.deleted_category_name,
                item.id,
                expected_revision,
                int(not item.trashed),
            ),
        )
        if updated.rowcount != 1:
            raise LibraryError("stale_revision")
        self.changed = True
        if item.trashed:
            from .rotation_records import remove_source

            remove_source(self, item.id)

    def write_item_metadata(self, previous, item):
        """Update an active Board without rewriting its frame or tags."""
        mutable_board_identity(item.id)
        if item.id != previous.id or item.revision != previous.revision + 1:
            raise LibraryError("stale_revision")
        assignments, parameters = metadata_assignments(previous, item)
        if item.captured_utc != previous.captured_utc:
            assignments.append("captured_utc=?")
            parameters.append(item.captured_utc)
        updated = self.connection.execute(
            f"UPDATE main.items SET {','.join(assignments)} "
            "WHERE id=? AND revision=? AND trashed=0",
            (*parameters, item.id, previous.revision),
        )
        if updated.rowcount != 1:
            raise LibraryError("stale_revision")
        self.changed = True

    def _shift(self, start, delta):
        # Move the suffix into a disjoint positive range first: SQLite's unique
        # indexes are immediate, so an in-place +/-1 update can collide mid-scan.
        offset = self.connection.execute(
            "SELECT category_count+1 FROM collection WHERE singleton=1"
        ).fetchone()[0]
        self.connection.execute(
            "UPDATE categories SET position=position+? WHERE active=1 AND position>=?",
            (offset, start),
        )
        self.connection.execute(
            "UPDATE categories SET position=position-?+? WHERE active=1 AND position>=?",
            (offset, delta, start + offset),
        )

    def activate_category(self, category, *, position=None):
        saved_position = self.connection.execute(
            "SELECT position FROM categories WHERE id=?", (SAVED_CATEGORY_ID,)
        ).fetchone()[0]
        position = saved_position if position is None else min(position, saved_position)
        self._shift(position, 1)
        self.connection.execute(
            "INSERT INTO categories VALUES (?,?,?,?,?,1) ON CONFLICT(id) DO UPDATE SET "
            "name=excluded.name,name_key=excluded.name_key,revision=excluded.revision,position=excluded.position,active=1",
            (
                category.id,
                category.name,
                comparison_key(category.name).encode("utf-8"),
                category.revision,
                position,
            ),
        )
        self.connection.execute(
            "UPDATE collection SET category_count=category_count+1 WHERE singleton=1"
        )
        self.changed = True

    def rename_category(self, category):
        self.connection.execute(
            "UPDATE categories SET name=?,name_key=?,revision=? WHERE id=?",
            (
                category.name,
                comparison_key(category.name).encode("utf-8"),
                category.revision,
                category.id,
            ),
        )
        self.changed = True

    def member_count(self, identity):
        return self.connection.execute(
            "SELECT count(*) FROM items WHERE category_id=? AND trashed=0", (identity,)
        ).fetchone()[0]

    def retire_members(self, category, disposition, timestamp):
        if disposition in {"keep", "delete"}:
            for (identity,) in self.connection.execute(
                "SELECT id FROM items WHERE id=? AND category_id=? AND trashed=0",
                (str(BLANK_SOURCE_ID), category.id),
            ):
                mutable_board_identity(identity)
        if disposition == "keep":
            self.connection.execute(
                "UPDATE main.items SET category_id=?,revision=revision+1 WHERE category_id=? AND trashed=0",
                (SAVED_CATEGORY_ID, category.id),
            )
        elif disposition == "delete":
            from .rotation_records import remove_source

            for (identity,) in self.connection.execute(
                "SELECT id FROM items WHERE category_id=? AND trashed=0", (category.id,)
            ).fetchall():
                remove_source(self, identity)
            self.connection.execute(
                "UPDATE main.items SET trashed=1,revision=revision+1,deleted_utc=?,deleted_category_name=? WHERE category_id=? AND trashed=0",
                (timestamp, category.name, category.id),
            )

    def deactivate_category(self, category):
        position = self.connection.execute(
            "SELECT position FROM categories WHERE id=?", (category.id,)
        ).fetchone()[0]
        self.connection.execute(
            "UPDATE categories SET active=0,revision=? WHERE id=?", (category.revision, category.id)
        )
        self._shift(position + 1, -1)
        self.connection.execute(
            "UPDATE collection SET category_count=category_count-1 WHERE singleton=1"
        )
        self.changed = True

    def purge(self, identity, revision):
        mutable_board_identity(identity)
        from .attribution_store import retire_purged_record
        from .rotation_records import remove_source

        remove_source(self, identity)
        self.connection.execute("DELETE FROM main.items WHERE id=?", (identity,))
        self.connection.execute("INSERT INTO markers VALUES (?,?)", (identity, revision))
        retire_purged_record(self.connection, identity, revision)
        self.changed = True

    def reorder_categories(self, order):
        offset = len(order) + 1
        self.connection.execute(
            "UPDATE categories SET position=position+? WHERE active=1", (offset,)
        )
        for position, identity in enumerate(order):
            self.connection.execute(
                "UPDATE categories SET position=? WHERE id=?", (position, identity)
            )
        self.changed = True

    def member_key(self, category_id, identity):
        row = self.connection.execute(
            "SELECT rank,id FROM items WHERE id=? AND category_id=? AND trashed=0",
            (identity, category_id),
        ).fetchone()
        if row is None:
            raise LibraryError("invalid_order")
        return -row[0], row[1]

    def reorder_items(self, order):
        for identity in order:
            mutable_board_identity(identity)
        highest = self.connection.execute(
            "UPDATE collection SET next_order=next_order+? WHERE singleton=1 RETURNING next_order",
            (len(order),),
        ).fetchone()[0]
        for index, identity in enumerate(order):
            self.connection.execute(
                "UPDATE main.items SET rank=?,revision=revision+1 WHERE id=?",
                (highest - index, identity),
            )
        self.changed = True
