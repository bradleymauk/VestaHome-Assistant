"""Exact additive owned-merge extension, committed with the owning content file."""

from .domain.library import LibraryError, _identity
from .library_database import LibraryStorageError

STATEMENTS = (
    "CREATE TABLE owned_merge_sources (source TEXT PRIMARY KEY,owner TEXT NOT NULL) STRICT",
    "CREATE TABLE owned_merge_origins (source TEXT NOT NULL,kind TEXT NOT NULL,identity TEXT NOT NULL,canonical TEXT NOT NULL,name TEXT NOT NULL,author TEXT,PRIMARY KEY(source,kind,identity),FOREIGN KEY(source) REFERENCES owned_merge_sources(source)) STRICT",
    "CREATE TABLE owned_merge_operations (operation TEXT PRIMARY KEY,actor BLOB NOT NULL CHECK(length(actor)=32),source TEXT NOT NULL,kind TEXT NOT NULL,identity TEXT NOT NULL,fingerprint TEXT NOT NULL,result TEXT NOT NULL) STRICT",
)
TABLES = ("owned_merge_sources", "owned_merge_origins", "owned_merge_operations")


def present(connection):
    return (
        connection.execute(
            "SELECT 1 FROM sqlite_schema WHERE name='owned_merge_sources'"
        ).fetchone()
        is not None
    )


def initialize(connection):
    if not present(connection):
        for statement in STATEMENTS:
            connection.execute(statement)


def validate(connection):
    actual = dict(
        connection.execute("SELECT name,sql FROM sqlite_schema WHERE name IN (?,?,?)", TABLES)
    )
    if actual != dict(zip(TABLES, STATEMENTS, strict=True)):
        raise LibraryStorageError("invalid_owned_merge_extension")
    for source, owner in connection.execute("SELECT source,owner FROM owned_merge_sources"):
        _identity(source)
        _identity(owner)
    for source, kind, identity, canonical, _name, _author in connection.execute(
        "SELECT * FROM owned_merge_origins"
    ):
        _identity(source)
        _identity(identity)
        _identity(canonical)
        if kind not in {
            "board",
            "history",
            "category",
            "catalog",
            "rotation",
            "rotation_category",
            "rotation_retired",
        }:
            raise LibraryError("invalid_owned_merge_extension")
