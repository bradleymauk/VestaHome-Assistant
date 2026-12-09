"""Bound small metadata scans to one SQLite-to-Python handoff per page."""

from json import loads

from .library_database import LibraryStorageError

PAGE_SIZE = 64
_MIN_ROWID = -(2**63)
_MAX_ROWID = 2**63 - 1


def metadata_rows(connection, table, columns):
    """Read source-owned TEXT/INTEGER columns from a rowid table in the caller's snapshot."""
    # Valid identities, timestamps and authors are all much smaller than this
    # cap. Reject an oversized or mistyped record before it enters an aggregate.
    column_list = ",".join(columns)
    invalid = " OR ".join(
        f"typeof({column}) NOT IN ('text','integer','null') OR length(CAST({column} AS BLOB))>4096"
        for column in columns
    )
    statement = (
        "SELECT max(page_rowid),json_group_array(CASE WHEN "
        f"{invalid} THEN NULL ELSE json_array({column_list}) END) "
        f"FROM (SELECT rowid AS page_rowid,{column_list} FROM {table} "
        "WHERE rowid>=? ORDER BY rowid LIMIT ?)"
    )
    first = _MIN_ROWID
    while True:
        last, encoded = connection.execute(statement, (first, PAGE_SIZE)).fetchone()
        rows = loads(encoded)
        for row in rows:
            if row is None:
                raise LibraryStorageError("invalid_library_store")
            yield row
        if len(rows) < PAGE_SIZE or last == _MAX_ROWID:
            return
        first = last + 1
