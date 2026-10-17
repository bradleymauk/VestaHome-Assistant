"""One durable virtual board, separate from saved items and Library generations."""

from dataclasses import dataclass
from datetime import UTC, datetime

from .domain.library import LibraryError
from .domain.message import LogicalMessage
from .library_database import LibraryStorageError
from .library_records import _timestamp


@dataclass(frozen=True, slots=True, repr=False)
class PlaygroundSnapshot:
    """Last committed virtual publication; never a physical observation."""

    message: LogicalMessage
    revision: int
    published_utc: str | None


def read(records):
    rows = records.connection.execute(
        "SELECT CASE WHEN length(CAST(payload AS BLOB))<=8192 THEN payload END, "
        "revision, CASE WHEN length(published_utc)<=40 THEN published_utc END "
        ", CASE WHEN published_utc IS NULL OR length(published_utc)<=40 THEN 1 ELSE 0 END "
        "FROM playground WHERE singleton=1 LIMIT 2"
    ).fetchall()
    try:
        if len(rows) != 1:
            raise ValueError()
        payload, revision, published, bounded = rows[0]
        if bounded != 1:
            raise ValueError()
        message = LogicalMessage.from_json(payload)
        if type(revision) is not int or not 0 <= revision < 2**63:
            raise ValueError()
        if revision == 0:
            if published is not None or message != LogicalMessage.blank():
                raise ValueError()
        else:
            _timestamp(published)
        return PlaygroundSnapshot(message, revision, published)
    except ValueError, TypeError, RecursionError:
        raise LibraryStorageError("invalid_library_store") from None


def publish(records, message, revision, now):
    if not isinstance(message, LogicalMessage) or type(revision) is not int or revision < 0:
        raise LibraryError("invalid_operation")
    current = read(records)
    if revision != current.revision:
        raise LibraryError("stale_playground")
    timestamp = now()
    if not isinstance(timestamp, datetime) or timestamp.utcoffset() is None:
        raise LibraryError("invalid_clock")
    published = timestamp.astimezone(UTC).isoformat().replace("+00:00", "Z")
    records.connection.execute(
        "UPDATE playground SET payload=?,revision=revision+1,published_utc=? WHERE singleton=1",
        (message.to_json(), published),
    )
    # This is not a saved-item mutation: no item, recovery archive, Library
    # generation, receipt or History entry is created by virtual publication.
    return PlaygroundSnapshot(message, revision + 1, published)
