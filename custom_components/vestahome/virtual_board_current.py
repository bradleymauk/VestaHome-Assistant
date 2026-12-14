"""Typed virtual Current rows on the caller's History transaction."""

from dataclasses import dataclass

from .domain.history import HistoryError
from .domain.library import LibraryError
from .domain.message import LogicalMessage, NoteMessage, decode_board_frame
from .history_repository import _digest
from .library_records import _timestamp


@dataclass(frozen=True, slots=True, repr=False)
class PlaygroundSnapshot:
    """Last durable Flagship publication, independent of device observation."""

    message: LogicalMessage
    revision: int
    published_utc: str | None


def read_frame(connection, product):
    """Decode one product's stored frame, checked against its content hash."""
    row = connection.execute(
        "SELECT frame,frame_hash,revision,published_utc FROM virtual_board_current WHERE product=?",
        (product,),
    ).fetchone()
    if row is None:
        return None
    payload, digest, revision, published = row
    try:
        if _digest(payload) != digest:
            raise ValueError()
        if product == "Flagship":
            _timestamp(published)
        return decode_board_frame(product, payload), revision, published
    except ValueError, TypeError, RecursionError:
        raise HistoryError("invalid_history_store") from None


def write_frame(connection, frame, *, revision=None, published=None):
    """Upsert just the changed product row inside its settlement transaction."""
    product = "Note" if isinstance(frame, NoteMessage) else "Flagship"
    payload = frame.to_json()
    connection.execute(
        "INSERT INTO virtual_board_current(product,frame,frame_hash,revision,published_utc) "
        "VALUES(?,?,?,?,?) ON CONFLICT(product) DO UPDATE SET frame=excluded.frame,"
        "frame_hash=excluded.frame_hash,revision=excluded.revision,published_utc=excluded.published_utc "
        "WHERE frame_hash<>excluded.frame_hash OR revision IS NOT excluded.revision "
        "OR published_utc IS NOT excluded.published_utc",
        (product, payload, _digest(payload), revision, published),
    )


def read_flagship(connection, _state):
    row = read_frame(connection, "Flagship")
    return PlaygroundSnapshot(*row) if row is not None else blank_flagship()


def blank_flagship():
    return PlaygroundSnapshot(LogicalMessage.blank(), 0, None)


def publish_flagship(connection, current, message, revision, published):
    if current.revision != revision:
        raise LibraryError("stale_playground")
    write_frame(connection, message, revision=revision + 1, published=published)
    return PlaygroundSnapshot(message, revision + 1, published)
