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


def write_frame(connection, frame, *, previous, revision=None, published=None):
    """Use the frame verified in this transaction. Return None for an untouched row."""
    product = "Note" if isinstance(frame, NoteMessage) else "Flagship"
    if previous == frame:
        # Note's aggregate revision and publication time live in target preferences.
        if revision is None:
            return None
        changed = connection.execute(
            "UPDATE virtual_board_current SET revision=?,published_utc=? "
            "WHERE product=? AND revision=?",
            (revision, published, product, revision - 1),
        )
        if changed.rowcount != 1:
            raise HistoryError("stale_history_publication")
        return frame
    payload = frame.to_json()
    connection.execute(
        "INSERT INTO virtual_board_current(product,frame,frame_hash,revision,published_utc) "
        "VALUES(?,?,?,?,?) ON CONFLICT(product) DO UPDATE SET frame=excluded.frame,"
        "frame_hash=excluded.frame_hash,revision=excluded.revision,published_utc=excluded.published_utc",
        (product, payload, _digest(payload), revision, published),
    )
    return frame


def read_flagship(connection, _state):
    row = read_frame(connection, "Flagship")
    return PlaygroundSnapshot(*row) if row is not None else blank_flagship()


def blank_flagship():
    return PlaygroundSnapshot(LogicalMessage.blank(), 0, None)


def publish_flagship(connection, current, message, revision, published):
    if current.revision != revision:
        raise LibraryError("stale_playground")
    write_frame(
        connection,
        message,
        previous=current.message if current.revision else None,
        revision=revision + 1,
        published=published,
    )
    return PlaygroundSnapshot(message, revision + 1, published)
