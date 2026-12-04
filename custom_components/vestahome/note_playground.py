"""Independent virtual Note current state, separate from physical and Flagship targets."""

import asyncio
import hashlib
import re
from datetime import UTC, datetime
from uuid import uuid4

from .domain import note_scheduling
from .domain.history import NOTE_HISTORY_TARGET, HistoryRecord, HistorySummary, identity
from .domain.message import NoteMessage, validate_board_frame
from .domain.scheduling import LIMIT, ScheduleError, pause_active

TARGET_ID = NOTE_HISTORY_TARGET
STORAGE_KEY = "vestahome.note_playground"
MAX_RECEIPTS = 256
_DIGEST = re.compile(r"[a-f0-9]{64}")


def _validate_receipts(receipts, revision, frame):
    if type(receipts) is not list or len(receipts) > MAX_RECEIPTS:
        raise ValueError("Invalid Note receipts.")
    owners = set()
    commits = set()
    for row in receipts:
        if type(row) is not dict or set(row) != {
            "owner",
            "expected",
            "revision",
            "committed",
            "fingerprint",
        }:
            raise ValueError("Invalid Note receipts.")
        owner, expected, settled = row["owner"], row["expected"], row["revision"]
        if (
            type(owner) is not list
            or len(owner) != 3
            or type(owner[0]) is not str
            or _DIGEST.fullmatch(owner[0]) is None
            or type(expected) is not int
            or expected < 0
            or type(settled) is not int
            or not 0 <= settled <= revision
            or type(row["committed"]) is not bool
            or type(row["fingerprint"]) is not str
            or _DIGEST.fullmatch(row["fingerprint"]) is None
        ):
            raise ValueError("Invalid Note receipts.")
        identity(owner[1])
        identity(owner[2])
        key = tuple(owner)
        if key in owners or settled == expected:
            raise ValueError("Invalid Note receipts.")
        owners.add(key)
        if row["committed"]:
            if settled != expected + 1 or settled in commits:
                raise ValueError("Invalid Note receipts.")
            if (
                settled == revision
                and row["fingerprint"] != hashlib.sha256(frame.to_json().encode()).hexdigest()
            ):
                raise ValueError("Invalid Note receipts.")
            commits.add(settled)


class NotePlayground:
    """Own the persisted frame and serialize revision-checked publications."""

    def __init__(self, store, *, dispatch_allowed=None):
        self._store = store
        self._dispatch_allowed = dispatch_allowed
        self._lock = asyncio.Lock()

    async def read(self):
        """Read the current verified frame."""
        async with self._lock:
            frame, revision, _, _, _ = await self._load()
            return frame, revision

    async def snapshot(self):
        """Return one consistent frame and its owner-controlled presentation."""
        async with self._lock:
            frame, revision, _, preferences, _ = await self._load()
            return self._snapshot(frame, revision, preferences)

    async def schedules(self):
        async with self._lock:
            _, revision, _, _, rows = await self._load()
            return self._schedule_snapshot(revision, rows)

    async def schedule_preview(self, revision, row_id):
        """Read one captured frame at the revision the administrator reviewed."""
        async with self._lock:
            _, current, _, _, rows = await self._load()
            if type(revision) is not int or revision != current:
                raise ScheduleError("stale_schedules")
            row = next((item for item in rows if item["id"] == row_id), None)
            if row is None:
                raise ScheduleError("invalid_note_schedule")
            return {
                "revision": current,
                "row_id": row_id,
                "target_id": TARGET_ID,
                "frame": NoteMessage.from_data(row["frame"]).to_data(),
            }

    async def change_schedule(
        self,
        revision,
        action,
        now,
        *,
        row_id=None,
        local=None,
        repeat=None,
        timezone=None,
        proposed=None,
    ):
        """Admit a typed edit under the same serialization as visibility and publication."""
        async with self._lock:
            frame, current, receipts, preferences, rows = await self._load()
            if revision != current:
                raise ScheduleError("stale_schedules")
            if action != "delete" and not preferences["visible"]:
                raise ScheduleError("note_schedule_hidden")
            candidate = None
            if action == "create":
                if (
                    sum(row["state"] != "missed" for row in rows) >= LIMIT
                    or type(proposed) is not NoteMessage
                ):
                    raise ScheduleError("invalid_note_schedule")
                row = note_scheduling.validate(
                    {
                        "id": str(uuid4()),
                        "target": TARGET_ID,
                        "product": "Note",
                        "state": "active",
                        "local": local,
                        "repeat": repeat,
                        "zone": timezone,
                        "frame": proposed.to_data(),
                    },
                    TARGET_ID,
                )
                note_scheduling.future(local, timezone, now)
                candidate, updated = row, rows
            else:
                row = next((item for item in rows if item["id"] == row_id), None)
                if row is None or action not in ("resume", "delete", "edit"):
                    raise ScheduleError("invalid_note_schedule")
                updated = [item for item in rows if item is not row]
                if action == "resume":
                    candidate = note_scheduling.resume(row, local, now)
                elif action == "edit":
                    if row["state"] == "missed":
                        raise ScheduleError("invalid_note_schedule")
                    edited = row | {"local": local, "repeat": repeat}
                    note_scheduling.validate(edited, TARGET_ID)
                    note_scheduling.future(local, row["zone"], now)
                    candidate = edited
            if candidate is not None:
                if note_scheduling.conflicts(candidate, updated):
                    raise ScheduleError("note_schedule_conflict")
                updated = [*updated, candidate]
            await self._save(frame, current + 1, receipts, preferences, updated)
            return self._schedule_snapshot(current + 1, updated)

    async def dispatch_schedules(self, now, *, started=None):
        """Commit due virtual occurrences and the resulting frame together."""
        async with self._lock:
            if self._dispatch_allowed is not None and not await self._dispatch_allowed():
                return
            frame, current, receipts, preferences, rows = await self._load()
            if not preferences["visible"] or not rows:
                return
            published = []
            next_frame, updated = note_scheduling.settle(
                rows, frame, now, started, published=published
            )
            if next_frame != frame or updated != rows:
                await self._save(
                    next_frame,
                    current + 1,
                    receipts,
                    preferences,
                    updated,
                    captures=tuple(self._capture(value, now) for value in published),
                )

    @staticmethod
    def _schedule_snapshot(revision, rows):
        return {
            "revision": revision,
            "entries": [
                {key: value for key, value in row.items() if key != "frame"} for row in rows
            ],
        }

    async def set_preferences(self, revision, *, visible=None, favorite=None):
        """Use absolute changes and reject stale or hidden-favorite requests."""
        if (
            type(revision) is not int
            or sum(value is not None for value in (visible, favorite)) != 1
            or any(value is not None and type(value) is not bool for value in (visible, favorite))
        ):
            raise ValueError("Invalid Note preferences.")
        async with self._lock:
            frame, current, receipts, previous, rows = await self._load()
            if revision != current or (favorite is True and not previous["visible"]):
                return self._snapshot(frame, current, previous) | {"committed": False}
            updated = previous.copy()
            if visible is not None:
                updated["visible"] = visible
                if not visible:
                    updated["favorite"] = False
                    rows = pause_active(rows, lambda _row: True)
            else:
                updated["favorite"] = favorite
            if updated != previous:
                current += 1
                await self._save(frame, current, receipts, updated, rows)
            return self._snapshot(frame, current, updated) | {"committed": True}

    async def publish(self, revision, frame):
        """Commit a frame only against the observed revision."""
        current, committed = await self.publish_snapshot(revision, frame)
        return NoteMessage.from_data(current["frame"]), current["revision"], committed

    async def publish_snapshot(self, revision, frame, *, publisher=None):
        """Commit the visible target and return the authoritative snapshot."""
        if type(revision) is not int or revision < 0 or not isinstance(frame, NoteMessage):
            raise ValueError("Invalid Note publication.")
        async with self._lock:
            current, observed_revision, receipts, preferences, rows = await self._load()
            if revision != observed_revision or not preferences["visible"]:
                return self._snapshot(current, observed_revision, preferences), False
            if frame != current:
                observed_revision += 1
                await self._save(
                    frame,
                    observed_revision,
                    receipts,
                    preferences,
                    rows,
                    captures=(self._capture(frame, datetime.now(UTC), publisher),),
                )
            return self._snapshot(frame, observed_revision, preferences), True

    async def paired(self, request, actor, check, *, publisher=None, before_commit=None):
        """Read the current frame or one exact actor-bound publication outcome."""
        if type(actor) is not str or _DIGEST.fullmatch(actor) is None:
            raise ValueError("Invalid Note actor.")
        async with self._lock:
            frame, revision, receipts, preferences, rows = await self._load()
            await check()
            op = request["op"]
            operation = request.get("operation")
            owner = (actor, request["collection"], operation)
            original = next((row for row in receipts if tuple(row["owner"]) == owner), None)
            if op == "note_pair_publish":
                proposed = request["frame"]
                fingerprint = hashlib.sha256(proposed.to_json().encode()).hexdigest()
                expected = request["revision"]
                if original is not None:
                    if (original["fingerprint"], original["expected"]) != (fingerprint, expected):
                        raise ValueError("Note operation identity was already used.")
                else:
                    if expected == revision and not preferences["visible"]:
                        raise ValueError("Note target is hidden.")
                    committed = expected == revision
                    if committed:
                        frame, revision = proposed, revision + 1
                    original = {
                        "owner": list(owner),
                        "fingerprint": fingerprint,
                        "expected": expected,
                        "revision": revision,
                        "committed": committed,
                    }
                    await self._save(
                        frame,
                        revision,
                        [*receipts, original][-MAX_RECEIPTS:],
                        preferences,
                        rows,
                        captures=(self._capture(frame, datetime.now(UTC), publisher),)
                        if committed
                        else (),
                        before_commit=before_commit,
                    )
            await check()
            receipt = (
                {
                    field: original[field]
                    for field in ("fingerprint", "expected", "revision", "committed")
                }
                if original is not None
                else None
            )
            return {
                **self._snapshot(frame, revision, preferences),
                "collection": request["collection"],
                "operation": operation,
                "receipt": receipt,
            }

    @staticmethod
    def _snapshot(frame, revision, preferences):
        return {
            "target_id": TARGET_ID,
            "frame": frame.to_data(),
            "revision": revision,
            **preferences,
        }

    @staticmethod
    def _capture(frame, at, publisher=None):
        return HistoryRecord(
            HistorySummary(
                str(uuid4()),
                TARGET_ID,
                "Playground Assistant Note",
                "playground",
                at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            ),
            frame,
            publisher,
        )

    async def _save(
        self, frame, revision, receipts, preferences, rows, *, captures=(), before_commit=None
    ):
        # A cancelled carrier stops waiting only after the atomic save drains.
        data = {
            "revision": revision,
            "frame": frame.to_data(),
            "receipts": receipts,
            "schedules": rows,
            **preferences,
        }
        with_history = getattr(self._store, "async_save_with_history", None)
        save = asyncio.create_task(
            with_history(data, captures, before_commit=before_commit)
            if with_history is not None
            else self._store.async_save(data)
        )
        try:
            await asyncio.shield(save)
        except asyncio.CancelledError:
            await save
            raise

    async def _load(self):
        data = await self._store.async_load()
        if data is None:
            return NoteMessage.blank(), 0, [], {"visible": True, "favorite": False}, []
        return self.validate_storage(data)

    @staticmethod
    def validate_storage(data):
        """Admit a persisted Note payload through the same checks as the live owner."""
        if type(data) is not dict:
            raise ValueError("Invalid Note storage.")
        revision = data.get("revision")
        if type(revision) is not int or revision < 0:
            raise ValueError("Invalid Note storage revision.")
        receipts = data.get("receipts", [])
        frame = validate_board_frame("Note", data.get("frame"))
        _validate_receipts(receipts, revision, frame)
        visible, favorite = data.get("visible", True), data.get("favorite", False)
        if type(visible) is not bool or type(favorite) is not bool or (favorite and not visible):
            raise ValueError("Invalid Note preferences.")
        return (
            frame,
            revision,
            receipts,
            {
                "visible": visible,
                "favorite": favorite,
            },
            note_scheduling.validate_rows(data.get("schedules", []), TARGET_ID, visible),
        )
