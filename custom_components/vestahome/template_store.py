"""Template overlays and exact receipts inside the admitted Library transaction."""

import hashlib
import json
from uuid import UUID, uuid4

from .domain.template_presets import PRESETS, PresetError, preset
from .library_database import LibraryStorageError, _off_loop

LIMIT = 2**63 - 1
SCHEMA = (
    "CREATE TABLE template_metadata (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "store_id TEXT CHECK(length(store_id)=36), generation INTEGER NOT NULL CHECK(generation>=0), "
    "CHECK(store_id IS NOT NULL OR generation=0)) STRICT",
    "CREATE TABLE template_states (id TEXT PRIMARY KEY CHECK(length(id) BETWEEN 1 AND 64), "
    "revision INTEGER NOT NULL CHECK(revision>=1), hidden INTEGER NOT NULL CHECK(hidden IN (0,1)), "
    "purged INTEGER NOT NULL CHECK(purged BETWEEN 0 AND hidden)) STRICT",
    "CREATE TABLE template_receipts (request_id TEXT PRIMARY KEY CHECK(length(request_id)=36), "
    "fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64), "
    "generation INTEGER NOT NULL UNIQUE CHECK(generation>0)) STRICT",
)


def identity(value):
    try:
        if type(value) is str and str(UUID(value)) == value and UUID(value).int:
            return value
    except ValueError:
        pass
    raise PresetError("invalid_template_request")


def mutation_fingerprint(command, store_id, generation, identities):
    """Admit a bounded immutable descriptor without opening a store."""
    identity(store_id)
    if (
        type(generation) is not int
        or not 0 <= generation < LIMIT
        or type(command) is not str
        or command not in ("hide", "restore", "purge")
        or type(identities) is not list
        or not 1 <= len(identities) <= len(PRESETS)
        or any(type(key) is not str for key in identities)
        or len(set(identities)) != len(identities)
    ):
        raise PresetError("invalid_template_request")
    for key in identities:
        preset(key)
    return hashlib.sha256(
        json.dumps([command, store_id, generation, identities], separators=(",", ":")).encode()
    ).hexdigest()


def _require(condition):
    if not condition:
        raise PresetError("templates_unavailable")


def read_rows(connection):
    """Bound even corrupt reads. An empty overlay is distinct from lost registration."""
    _require(connection.in_transaction)
    _require(connection.execute("PRAGMA main.journal_mode").fetchone() == ("delete",))
    rows = connection.execute(
        "SELECT singleton,store_id,generation FROM template_metadata LIMIT 2"
    ).fetchall()
    _require(len(rows) == 1 and rows[0][0] == 1)
    _, store_id, generation = rows[0]
    states = connection.execute(
        "SELECT id,revision,hidden,purged FROM template_states LIMIT ?",
        (len(PRESETS) + 1,),
    ).fetchall()
    if store_id is None:
        _require(not states and generation == 0)
    else:
        identity(store_id)
        _require(type(generation) is int and 0 <= generation <= LIMIT)
        by_id = {row[0]: row for row in states}
        _require(len(states) == len(PRESETS) and by_id.keys() == {item.id for item in PRESETS})
        states = [by_id[item.id] for item in PRESETS]
        for _, revision, hidden, purged in states:
            _require(type(revision) is int and 1 <= revision <= min(LIMIT, generation + 1))
            _require(hidden in (0, 1) and purged in (0, 1) and (not purged or hidden))
    receipts = connection.execute(
        "SELECT request_id,fingerprint,generation FROM template_receipts ORDER BY generation LIMIT 257"
    ).fetchall()
    _require(len(receipts) <= 256)
    for request_id, fingerprint, committed in receipts:
        identity(request_id)
        _require(type(fingerprint) is str and len(fingerprint) == 64)
        _require(all(char in "0123456789abcdef" for char in fingerprint))
        _require(type(committed) is int and 1 <= committed <= generation)
    return store_id, generation, states, receipts


def _snapshot(store_id, generation, states):
    if store_id is None:
        return {"state": "uninitialized"}
    return {
        "state": "ready",
        "store_id": store_id,
        "generation": str(generation),
        "entries": [
            {
                "id": key,
                "revision": str(revision),
                "hidden": bool(hidden),
                "purged": bool(purged),
            }
            for key, revision, hidden, purged in states
        ],
    }


def stage(connection, command, generation, identities, current, states):
    """Stage an admitted selection. The Library owns the receipt and commit fence."""
    if current != generation:
        raise PresetError("stale_templates")
    selected = [row for row in states if row[0] in identities]
    if len(selected) != len(identities) or any(
        revision == LIMIT or purged or bool(hidden) != (command != "hide")
        for _, revision, hidden, purged in selected
    ):
        raise PresetError("stale_templates")
    connection.executemany(
        "UPDATE template_states SET revision=revision+1,hidden=?,purged=? WHERE id=?",
        ((int(command != "restore"), int(command == "purge"), key) for key in identities),
    )
    connection.execute("UPDATE template_metadata SET generation=generation+1 WHERE singleton=1")


class TemplateStore:
    """One authorized request on the Library worker. No independent file or connection."""

    def __init__(self, repository, access, before_commit):
        if not access.principal.controller:
            raise PresetError("connected_unauthorized")
        self.repository = repository
        self.access = access
        self.before_commit = before_commit

    def _run(self, operation, *, write):
        _off_loop()

        def apply(catalog):
            connection = catalog.connection
            return operation(connection, *read_rows(connection))

        try:
            return self.repository._transaction(
                apply,
                access=self.access,
                write=write,
                before_commit=self.before_commit if write else None,
            )
        except LibraryStorageError:
            raise PresetError("templates_unavailable") from None

    def initialize(self):
        def enable(connection, store_id, generation, states, _receipts):
            if store_id is None:
                store_id = str(uuid4())
                connection.execute(
                    "UPDATE template_metadata SET store_id=? WHERE singleton=1", (store_id,)
                )
                states = [(item.id, 1, 0, 0) for item in PRESETS]
                connection.executemany("INSERT INTO template_states VALUES (?,?,?,?)", states)
            return _snapshot(store_id, generation, states)

        return self._run(enable, write=True)

    def snapshot(self):
        return self._run(
            lambda _, store_id, generation, states, _receipts: _snapshot(
                store_id, generation, states
            ),
            write=False,
        )

    def mutate(self, command, request_id, store_id, generation, identities):
        identity(request_id)
        fingerprint = mutation_fingerprint(command, store_id, generation, identities)

        def edit(connection, current_id, current, states, receipts):
            if current_id != store_id:
                raise PresetError("template_store_changed")
            for key, digest, committed in receipts:
                if key == request_id:
                    if digest != fingerprint:
                        raise PresetError("template_operation_reused")
                    return {"store_id": store_id, "generation": str(committed)}
            stage(connection, command, generation, identities, current, states)
            if len(receipts) == 256:
                connection.execute(
                    "DELETE FROM template_receipts WHERE request_id=?", (receipts[0][0],)
                )
            connection.execute(
                "INSERT INTO template_receipts VALUES (?,?,?)",
                (request_id, fingerprint, generation + 1),
            )
            return {"store_id": store_id, "generation": str(generation + 1)}

        return self._run(edit, write=True)
