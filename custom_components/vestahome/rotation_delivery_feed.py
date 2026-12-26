"""Bounded confirmed delivery journal in History."""

from uuid import uuid4

from .domain.library import _identity
from .domain.rotation_execution import SlotOutcome, valid_name

STATEMENT = (
    "CREATE TABLE rotation_delivery_feed(sequence INTEGER PRIMARY KEY, token TEXT NOT NULL,"
    " run TEXT, name TEXT, first INTEGER CHECK(first IN (0,1))) STRICT"
)
WINDOW = 4096
PAGE = 64


def validate(connection):
    from .library_database import LibraryStorageError

    rows = connection.execute(
        "SELECT * FROM rotation_delivery_feed ORDER BY sequence LIMIT ?", (WINDOW + 2,)
    ).fetchall()
    if not rows or len(rows) > WINDOW + 1 or rows[0][0] != 0 or rows[0][2:] != (None,) * 3:
        raise LibraryStorageError("invalid_library_store")
    _identity(rows[0][1])
    expected = rows[1][0] if len(rows) > 1 else 1
    for sequence, token, run, name, first in rows[1:]:
        if sequence != expected or sequence < 1 or first not in (0, 1) or not valid_name(name):
            raise LibraryStorageError("invalid_library_store")
        for value in (token, run):
            _identity(value)
        expected += 1


def seed(connection):
    connection.execute(
        "INSERT INTO rotation_delivery_feed VALUES(0,?,NULL,NULL,NULL)", (str(uuid4()),)
    )


def append(connection, run, *, schema="main"):
    sequence = (
        connection.execute(
            f"SELECT MAX(sequence) FROM {schema}.rotation_delivery_feed"  # noqa: S608 -- admitted schema
        ).fetchone()[0]
        + 1
    )
    connection.execute(
        f"INSERT INTO {schema}.rotation_delivery_feed VALUES(?,?,?,?,?)",  # noqa: S608 -- admitted schema
        (
            sequence,
            str(uuid4()),
            str(run.id),
            run.name,
            int(not any(slot.outcome == SlotOutcome.PUBLISHED for slot in run.slots[:-1])),
        ),
    )
    connection.execute(
        f"DELETE FROM {schema}.rotation_delivery_feed WHERE sequence BETWEEN 1 AND ?",
        (sequence - WINDOW,),
    )


def empty(collection, request):
    """Use the installation cursor before its first durable execution write."""
    gap = request["after"] is not None and (
        request["after"] != 0 or request["epoch"] != collection or request["token"] != collection
    )
    return dict(epoch=collection, position=0, token=collection, gap=gap, more=False, deliveries=[])


def read(connection, request):
    high, last = connection.execute(
        "SELECT sequence,token FROM rotation_delivery_feed ORDER BY sequence DESC LIMIT 1"
    ).fetchone()
    epoch = connection.execute(
        "SELECT token FROM rotation_delivery_feed WHERE sequence=0"
    ).fetchone()[0]
    after = request["after"]
    if after is None:
        return dict(epoch=epoch, position=high, token=last, gap=False, more=False, deliveries=[])
    same_epoch = request["epoch"] == epoch
    if not same_epoch or after >= high:
        gap = not same_epoch or after != high or request["token"] != last
        return dict(epoch=epoch, position=high, token=last, gap=gap, more=False, deliveries=[])
    anchor = connection.execute(
        "SELECT token FROM rotation_delivery_feed WHERE sequence=?", (after,)
    ).fetchone()
    if anchor and anchor[0] != request["token"]:
        return dict(epoch=epoch, position=high, token=last, gap=True, more=False, deliveries=[])
    rows = connection.execute(
        "SELECT * FROM rotation_delivery_feed WHERE sequence>? ORDER BY sequence LIMIT ?",
        (after, PAGE),
    ).fetchall()
    gap = bool(rows and rows[0][0] != after + 1)
    position, token = rows[-1][:2] if rows else (after, request["token"])
    deliveries = [
        dict(position=n, token=t, run=r, name=name, first=bool(first))
        for n, t, r, name, first in rows
    ]
    return dict(
        epoch=epoch,
        position=position,
        token=token,
        gap=gap,
        more=position < high,
        deliveries=deliveries,
    )
