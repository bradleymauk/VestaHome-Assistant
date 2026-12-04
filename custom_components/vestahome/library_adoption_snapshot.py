"""Read-only, bounded adoption/Library cross-admission for coherent bundles."""

import json

from .domain.library import _identity
from .domain.message import _reject_constant, _unique_object
from .gateway_library_response import _counter, _date, _fields
from .library_adoption_receipts import MAX_OPERATIONS, MAX_RECEIPT_BYTES, _fail, check_scope
from .library_catalog_repository import CatalogRepository
from .library_database import _off_loop
from .library_installation import InstallationRepository


def _created(connection, value, field, maximum, identities):
    entries = value[field]
    if type(entries) is not list or len(entries) > maximum:
        _fail()
    for entry in entries:
        _fields(entry, "id revision")
        identity = _identity(entry["id"])
        if entry["revision"] != "1" or identity in identities:
            _fail()
        identities.add(identity)
        if field == "categories":
            sql = "SELECT revision FROM categories WHERE id=?"
            args = (identity,)
        else:
            sql = "SELECT revision FROM items WHERE id=? UNION ALL SELECT revision FROM markers WHERE id=?"
            args = (identity, identity)
        row = connection.execute(sql, args).fetchall()
        if len(row) != 1 or type(row[0][0]) is not int or row[0][0] < 1:
            _fail()


def _result(connection, payload, generation):
    if type(payload) is not bytes or not 1 <= len(payload) <= MAX_RECEIPT_BYTES:
        _fail()
    value = json.loads(
        payload.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant
    )
    _fields(value, "generation committed categories boards")
    _counter(value["generation"], True)
    committed_generation = int(value["generation"])
    if committed_generation > generation or value["committed"] is None:
        _fail()
    _date(value["committed"])
    identities = set()
    _created(connection, value, "categories", 16, identities)
    _created(connection, value, "boards", 32, identities)
    if not identities:
        _fail()
    return committed_generation


def _read(catalog, check):
    connection = catalog.connection
    if connection.execute("PRAGMA adoption_metadata.quick_check(1)").fetchone() != ("ok",):
        _fail()
    states = connection.execute("SELECT * FROM adoption_metadata.state LIMIT 2").fetchall()
    if len(states) != 1:
        _fail()
    singleton, collection, sequence, high_water = states[0]
    if (
        singleton != 1
        or type(sequence) is not int
        or not 0 <= sequence <= MAX_OPERATIONS
        or type(high_water) is not int
        or high_water < 0
    ):
        _fail()
    expected_collection = connection.execute("SELECT collection_id FROM collection").fetchone()[0]
    check_scope(connection, expected_collection, catalog.records.generation)
    rows = connection.execute(
        "SELECT sequence,CASE WHEN length(nonce)=36 THEN nonce END,"
        "CASE WHEN length(fingerprint)=32 THEN fingerprint END,"
        "CASE WHEN result IS NULL OR length(result)<=8192 THEN result ELSE 0 END "
        "FROM adoption_metadata.originals ORDER BY sequence LIMIT ?",
        (MAX_OPERATIONS + 1,),
    ).fetchall()
    if len(rows) != sequence:
        _fail()
    nonces, committed_generations = set(), set()
    for expected, (actual, nonce, fingerprint, payload) in enumerate(rows, 1):
        if check is not None:
            check()
        if (
            actual != expected
            or _identity(nonce) in nonces
            or type(fingerprint) is not bytes
            or len(fingerprint) != 32
        ):
            _fail()
        nonces.add(nonce)
        if payload is not None:
            generation = _result(connection, payload, catalog.records.generation)
            if generation in committed_generations:
                _fail()
            committed_generations.add(generation)
    if high_water != max(committed_generations, default=0):
        _fail()
    return tuple(states[0]), tuple(rows)


def snapshot(repository, store, *, check=None):
    """Validate both participants in one read transaction, without initialization."""
    _off_loop()
    if type(repository) is InstallationRepository:
        repository = repository.repository
    from .connected_library_repository import is_connected_repository

    if type(repository) is not CatalogRepository and not is_connected_repository(repository):
        _fail()
    try:
        with store.participating():
            # Offline coherent read admission only; this never executes a mutation
            # or grants an actor access through the connected command boundary.
            return CatalogRepository._transaction(repository, lambda catalog: _read(catalog, check))
    except ValueError, TypeError, KeyError, UnicodeError, RecursionError:
        _fail()
