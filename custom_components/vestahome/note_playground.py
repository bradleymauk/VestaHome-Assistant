"""Independent virtual Note current state, separate from physical and Flagship targets."""

import asyncio
import hashlib
import hmac
import json
import re
from datetime import UTC, datetime
from uuid import uuid4

from .domain import note_scheduling
from .domain.board_settings import identity as area_identity
from .domain.history import NOTE_HISTORY_TARGET, HistoryRecord, HistorySummary, identity
from .domain.message import NoteMessage, validate_board_frame
from .domain.scheduling import LIMIT, ScheduleError, pause_active
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .publication_author import ASSISTANT_ACTOR, schedule_creator_actor

TARGET_ID = NOTE_HISTORY_TARGET
STORAGE_KEY = "vestahome.note_playground"
VISIBILITY_SIGNAL = "vestahome_note_playground_visibility"
NOTE_STORAGE_FIELDS = frozenset(
    {
        "revision",
        "frame",
        "receipts",
        "visible",
        "favorite",
        "schedules",
        "schedule_receipts",
        "schedule_revision",
        "profile",
    }
)
MAX_RECEIPTS = 256
_DIGEST = re.compile(r"[a-f0-9]{64}")
_SCHEDULE_FRAME_KEY = uuid4().bytes


def note_profile(value):
    if (
        type(value) is not dict
        or set(value) != {"appearance", "area_id"}
        or value["appearance"] not in ("Black", "White")
    ):
        raise ValueError("Invalid Note board profile.")
    if value["area_id"] is not None:
        area_identity(value["area_id"])
    return dict(value)


def _favorite_fingerprint(favorite):
    return hashlib.sha256(b"favorite:true" if favorite else b"favorite:false").hexdigest()


def _validate_receipts(receipts, revision, frame, preferences):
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
        } | ({"kind"} if row.get("kind") == "favorite" else set()):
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
        favorite = row.get("kind") == "favorite"
        if favorite and row["fingerprint"] not in {
            _favorite_fingerprint(False),
            _favorite_fingerprint(True),
        }:
            raise ValueError("Invalid Note receipts.")
        if row["committed"]:
            if settled != expected + 1 or settled in commits:
                raise ValueError("Invalid Note receipts.")
            if settled == revision:
                fingerprint = (
                    _favorite_fingerprint(preferences["favorite"])
                    if favorite
                    else hashlib.sha256(frame.to_json().encode()).hexdigest()
                )
                if row["fingerprint"] != fingerprint or favorite and not preferences["visible"]:
                    raise ValueError("Invalid Note receipts.")
            commits.add(settled)


class NotePlayground:
    """Own the persisted frame and serialize revision-checked publications."""

    def __init__(self, store, *, dispatch_allowed=None, activity=None):
        self._activity = activity
        self._store = store
        self._dispatch_allowed = dispatch_allowed
        self._lock = asyncio.Lock()
        self.visibility_epoch = 0
        self.startup_visibility_revision = None
        self._rotation_presentation = None

    def activity(self, kind, **details):
        if self._activity is not None:
            try:
                self._activity(kind, **details)
            except Exception:
                # Activity cannot change a confirmed publication or its receipt.
                pass

    async def read(self):
        """Read the current verified frame."""
        async with self._lock:
            frame, revision, _ = await self._load_current()
            return frame, revision

    async def can_dispatch(self):
        return self._dispatch_allowed is None or await self._dispatch_allowed()

    async def snapshot(self):
        """Return one consistent frame and its owner-controlled presentation."""
        async with self._lock:
            frame, revision, preferences = await self._load_current()
            self._adopt_startup_visibility(preferences)
            return self._current_snapshot(frame, revision, preferences)

    async def schedules(self, access=None, quiet=None):
        async with self._lock:
            _, _, _, preferences, rows, _, revision = await self._load()
            return self._schedule_snapshot(revision, rows, preferences, access, quiet)

    async def native_schedule_metadata(self):
        """Capture visibility and content-free metadata for the native calendar."""
        async with self._lock:
            _, _, _, preferences, rows, _, _ = await self._load()
            return (
                preferences["visible"],
                self.visibility_epoch,
                [
                    {key: row[key] for key in ("id", "local", "zone", "repeat", "state")}
                    | {"ownership": row.get("ownership", {})}
                    for row in rows
                ],
            )

    async def schedule_original(self, actor, request_id, access=None, quiet=None):
        """Return commit evidence only for the actor that submitted the schedule change."""
        async with self._lock:
            _, _, _, preferences, rows, receipts, revision = await self._load()
            settled = next(
                (
                    row
                    for row in receipts
                    if (row["actor"], row["request_id"]) == (actor, request_id)
                ),
                None,
            )
            return self._schedule_snapshot(revision, rows, preferences, access, quiet) | {
                "receipt": self._schedule_receipt(settled)
            }

    @staticmethod
    def _schedule_receipt(row):
        return {key: row[key] for key in ("request_id", "revision")} if row is not None else None

    async def schedule_preview(self, revision, row_id, access=None):
        """Read one permitted frame at the exact reviewed Schedule revision."""
        async with self._lock:
            _, _, _, _, rows, _, current = await self._load()
            if type(revision) is not int or revision != current:
                raise ScheduleError("stale_schedules")
            row = next((item for item in rows if item["id"] == row_id), None)
            if row is None:
                raise ScheduleError("invalid_note_schedule")
            if note_scheduling.permissions(row, access)["redacted"]:
                raise ScheduleError("connected_unauthorized")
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
        row_ids=None,
        local=None,
        repeat=None,
        timezone=None,
        proposed=None,
        admission=None,
        operation=None,
        before_commit=None,
        access=None,
        private=None,
        quiet=None,
        confirmed=False,
    ):
        """Admit a typed edit under the same serialization as visibility and publication."""
        if (
            before_commit is not None
            and getattr(self._store, "async_save_with_history", None) is None
        ):
            raise ScheduleError("schedules_unavailable")
        async with self._lock:
            (
                frame,
                current,
                receipts,
                preferences,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = await self._load()
            if operation is not None and any(
                (row["actor"], row["request_id"]) == operation for row in schedule_receipts
            ):
                raise ScheduleError("schedule_action_pending")
            if revision != schedule_revision:
                raise ScheduleError("stale_schedules")
            if action not in ("delete", "delete_selected") and not preferences["visible"]:
                raise ScheduleError("note_schedule_hidden")
            candidate = None
            if action == "create":
                if (
                    sum(row["state"] != "missed" for row in rows) >= LIMIT
                    or type(proposed) is not NoteMessage
                    or row_id is not None
                    and any(row["id"] == row_id for row in rows)
                ):
                    raise ScheduleError("invalid_note_schedule")
                row = note_scheduling.validate(
                    {
                        "id": row_id or str(uuid4()),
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
                if access is not None and not access.actor.controller:
                    row["ownership"] = dict(
                        group=access.principal.group,
                        creator=access.actor.client,
                        authorized_by=access.actor.client,
                        private=private is True,
                        approval=None,
                    )
                elif private:
                    raise ScheduleError("connected_unauthorized")
                note_scheduling.future(local, timezone, now)
                candidate, updated = row, rows
            elif action == "delete_selected":
                if not row_ids or not row_ids.issubset({row["id"] for row in rows}):
                    raise ScheduleError("invalid_note_schedule")
                if any(
                    not note_scheduling.permissions(row, access)["can_cancel"]
                    for row in rows
                    if row["id"] in row_ids
                ):
                    raise ScheduleError("connected_unauthorized")
                updated = [row for row in rows if row["id"] not in row_ids]
            else:
                row = next((item for item in rows if item["id"] == row_id), None)
                if row is None or action not in ("resume", "delete", "edit", "retime"):
                    raise ScheduleError("invalid_note_schedule")
                permission = {"delete": "can_cancel", "retime": "can_retime"}.get(
                    action, "can_edit"
                )
                if not note_scheduling.permissions(row, access)[permission]:
                    raise ScheduleError("connected_unauthorized")
                updated = [item for item in rows if item is not row]
                if action == "resume":
                    candidate = note_scheduling.resume(row, local, now)
                elif action in ("edit", "retime"):
                    if row["state"] == "missed":
                        raise ScheduleError("invalid_note_schedule")
                    if proposed is not None and proposed.to_data() != row["frame"]:
                        raise ScheduleError("invalid_schedule_edit")
                    edited = row | {"local": local, "repeat": repeat}
                    note_scheduling.validate(edited, TARGET_ID)
                    note_scheduling.future(local, row["zone"], now)
                    candidate = edited
            if candidate is not None:
                if "ownership" in candidate and access is not None and action in ("edit", "resume"):
                    candidate["ownership"] = candidate["ownership"] | {
                        "authorized_by": access.actor.client,
                        **(
                            {"private": private} if action == "edit" and private is not None else {}
                        ),
                    }
                if quiet is not None:
                    candidate = note_scheduling.authorize_timing(
                        candidate, access, quiet, confirmed, resume=action == "resume"
                    )
                if note_scheduling.conflicts(candidate, updated):
                    raise ScheduleError("note_schedule_conflict")
                updated = [*updated, candidate]
            settled = None
            schedule_revision += 1
            if operation is not None:
                actor, request_id = operation
                settled = {"actor": actor, "request_id": request_id, "revision": schedule_revision}
                schedule_receipts = [*schedule_receipts, settled][-MAX_RECEIPTS:]
                note_scheduling.validate_receipts(schedule_receipts, schedule_revision)
            await self._save(
                frame,
                current + 1,
                receipts,
                preferences,
                updated,
                schedule_receipts,
                schedule_revision=schedule_revision,
                admission=admission,
                before_commit=before_commit,
                reservation=candidate,
            )
            result = self._schedule_snapshot(schedule_revision, updated, preferences, access, quiet)
            return result | {"receipt": self._schedule_receipt(settled)} if settled else result

    async def dispatch_schedules(self, now, *, started=None, review_owned=None):
        """Commit due virtual occurrences and the resulting frame together."""
        async with self._lock:
            if self._dispatch_allowed is not None and not await self._dispatch_allowed():
                return
            (
                frame,
                current,
                receipts,
                preferences,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = await self._load(dispatch=True)
            if not preferences["visible"] or not rows:
                return
            owned = [
                row
                for row in rows
                if row["state"] == "active" and row.get("ownership", {}).get("group")
            ]
            before_commit = None
            dispatch_rows = rows
            quiet = None
            if review_owned is not None:
                denied, before_commit, quiet = await review_owned(owned)
                dispatch_rows = pause_active(rows, lambda row: row["id"] in denied)
            elif owned:
                return
            published = []
            reservations = getattr(self._store, "rotation_reservations", None)
            next_frame, updated = note_scheduling.settle(
                dispatch_rows,
                frame,
                now,
                started,
                published=published,
                rotation_reservations=reservations or (),
                quiet=quiet,
            )
            if next_frame != frame or updated != rows:
                await self._save(
                    next_frame,
                    current + 1,
                    receipts,
                    preferences,
                    updated,
                    schedule_receipts,
                    schedule_revision=schedule_revision + 1,
                    captures=tuple(
                        self._capture(value, now, schedule_creator_actor(row) or ASSISTANT_ACTOR)
                        for row, value in published
                    ),
                    dispatch_reservations=reservations,
                    before_commit=before_commit,
                )
                for _ in published:
                    self.activity("published", source="schedule")
                previous_misses = {row["id"] for row in rows if row["state"] == "missed"}
                for row in updated:
                    if row["state"] == "missed" and row["id"] not in previous_misses:
                        reason = (
                            "invalid_local_time"
                            if row.get("clock_gap")
                            else "rotation_conflict"
                            if row.get("schedule_conflict")
                            else "quiet_hours"
                            if row.get("quiet_blocked")
                            else "late"
                        )
                        self.activity("schedule_skipped", source="schedule", reason=reason)

    def _schedule_snapshot(self, revision, rows, preferences, access, quiet=None):
        entries = []
        for row in rows:
            permissions = note_scheduling.permissions(row, access)
            fields = ("id", "target", "product", "local", "repeat", "zone", "state", "series")
            if not permissions["redacted"]:
                fields += ("clock_gap", "schedule_conflict", "quiet_blocked")
            summary = {key: row[key] for key in fields if key in row}
            if not permissions["redacted"]:
                summary["frame_fingerprint"] = self._schedule_frame_fingerprint(
                    row["id"], row["frame"]
                )
            if quiet is not None:
                summary.update(note_scheduling.quiet_status(row, quiet))
            entries.append(summary | permissions)
        return {
            "target_id": TARGET_ID,
            "visible": preferences["visible"],
            "revision": revision,
            "entries": entries,
        }

    @staticmethod
    def _schedule_frame_fingerprint(row_id, frame):
        """Prove equal captured content without exposing it or persisting a new field."""
        canonical = json.dumps((row_id, frame), sort_keys=True, separators=(",", ":")).encode()
        return hmac.digest(_SCHEDULE_FRAME_KEY, canonical, "sha256").hex()

    async def set_preferences(
        self,
        revision,
        *,
        visible=None,
        favorite=None,
        profile=None,
        admission=None,
        admit_area_change=None,
    ):
        """Use absolute changes and reject stale or hidden-favorite requests."""
        if (
            type(revision) is not int
            or sum(value is not None for value in (visible, favorite, profile)) != 1
            or any(value is not None and type(value) is not bool for value in (visible, favorite))
        ):
            raise ValueError("Invalid Note preferences.")
        if profile is not None:
            profile = note_profile(profile)
        async with self._lock:
            (
                frame,
                current,
                receipts,
                previous,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = await self._load()
            if admission is not None:
                admission()
            if revision != current or (favorite is True and not previous["visible"]):
                return self._snapshot(frame, current, previous) | {"committed": False}
            updated = (
                previous | {"profile": profile}
                if profile is not None
                else self._preferences(previous, visible, favorite)
            )
            if visible is False:
                if previous["visible"]:
                    updated["startup_hidden_revision"] = current + 1
                rows = pause_active(rows, lambda _row: True)
            if updated != previous:
                area = profile["area_id"] if profile is not None else None
                check_area = (
                    admit_area_change is not None
                    and profile is not None
                    and area != previous.get("profile", {}).get("area_id")
                )

                def commit_admission():
                    if admission is not None:
                        admission()
                    admit_area_change(area)

                current += 1
                await self._save(
                    frame,
                    current,
                    receipts,
                    updated,
                    rows,
                    schedule_receipts,
                    schedule_revision=schedule_revision
                    + (updated["visible"] != previous["visible"]),
                    admission=commit_admission if check_area else admission,
                )
                if updated["visible"] != previous["visible"]:
                    self.visibility_epoch += 1
            return self._snapshot(frame, current, updated) | {"committed": True}

    def _adopt_startup_visibility(self, preferences):
        self.startup_visibility_revision = (
            preferences.get("startup_hidden_revision", 0) if preferences["visible"] else None
        )

    @staticmethod
    def _preferences(previous, visible, favorite):
        if visible is not None:
            return previous | {"visible": visible, "favorite": visible and previous["favorite"]}
        return previous | {"favorite": favorite}

    async def publication(
        self,
        request,
        actor,
        check,
        *,
        publisher=None,
        saver=None,
        admission=None,
        before_commit=None,
        activity_source="manual",
        activity_context=None,
        rotation_options=None,
    ):
        """Read the current frame or one exact actor-bound publication outcome."""
        if type(actor) is not str or _DIGEST.fullmatch(actor) is None:
            raise ValueError("Invalid Note actor.")
        async with self._lock:
            (
                frame,
                revision,
                receipts,
                preferences,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = await self._load()
            await check()
            op = request["op"]
            operation = request.get("operation")
            owner = (actor, request["collection"], operation)
            original = next((row for row in receipts if tuple(row["owner"]) == owner), None)
            favorite = op in {"board_settings_update", "board_settings_original"}
            if original is not None and favorite != (original.get("kind") == "favorite"):
                raise ValueError("Note operation identity was already used.")
            if op in {"publish_execute", "board_settings_update"}:
                if (
                    favorite
                    and before_commit is not None
                    and not hasattr(self._store, "async_save_with_history")
                ):
                    raise ValueError("Paired Note settings require the transactional Note store.")
                proposed = request["favorite"] if favorite else request["frame"]
                if (
                    (
                        type(proposed) is not bool
                        if favorite
                        else not isinstance(proposed, NoteMessage)
                    )
                    or type(request["revision"]) is not int
                    or request["revision"] < 0
                ):
                    raise ValueError("Invalid Note change.")
                fingerprint = (
                    _favorite_fingerprint(proposed)
                    if favorite
                    else hashlib.sha256(proposed.to_json().encode()).hexdigest()
                )
                expected = request["revision"]
                if original is not None:
                    if (original["fingerprint"], original["expected"]) != (fingerprint, expected):
                        raise ValueError("Note operation identity was already used.")
                else:
                    committed = expected == revision
                    captures = ()
                    if committed:
                        if not preferences["visible"]:
                            raise ValueError("Note target is hidden.")
                        if favorite:
                            if preferences["favorite"] == proposed:
                                raise ValueError("Note favorite is unchanged.")
                            preferences = self._preferences(preferences, None, proposed)
                        else:
                            frame = proposed
                            captures = (self._capture(frame, datetime.now(UTC), publisher, saver),)
                        revision += 1
                    original = {
                        "owner": list(owner),
                        "fingerprint": fingerprint,
                        "expected": expected,
                        "revision": revision,
                        "committed": committed,
                    }
                    if favorite:
                        original["kind"] = "favorite"
                    await self._save(
                        frame,
                        revision,
                        [*receipts, original][-MAX_RECEIPTS:],
                        preferences,
                        rows,
                        schedule_receipts,
                        schedule_revision=schedule_revision,
                        captures=captures,
                        before_commit=before_commit,
                        admission=admission,
                        rotation_options=rotation_options if captures else None,
                    )
                    if captures:
                        kind = "rotation_member" if activity_source == "rotation" else "published"
                        self.activity(kind, source=activity_source, context=activity_context)
            await check()
            receipt = (
                {
                    field: original[field]
                    for field in ("fingerprint", "expected", "revision", "committed")
                }
                if original is not None
                else None
            )
            snapshot = (
                self._current_snapshot(frame, revision, preferences)
                if operation is None
                else self._snapshot(frame, revision, preferences)
            )
            return {
                **snapshot,
                "collection": request["collection"],
                "operation": operation,
                "receipt": receipt,
            }

    def _current_snapshot(self, frame, revision, preferences):
        result = self._snapshot(frame, revision, preferences)
        hint = self._rotation_presentation
        if preferences["visible"] and hint is not None and hint[0] == revision:
            result["rotation_transition"] = dict(hint[1])
        return result

    @staticmethod
    def _snapshot(frame, revision, preferences):
        result = {
            "target_id": TARGET_ID,
            "frame": frame.to_data(),
            "revision": revision,
            "visible": preferences["visible"],
            "favorite": preferences["favorite"],
        }
        if "profile" in preferences:
            result["profile"] = preferences["profile"]
        return result

    @staticmethod
    def _capture(frame, at, publisher=None, saver=None):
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
            saver=saver,
        )

    async def _save(
        self,
        frame,
        revision,
        receipts,
        preferences,
        rows,
        schedule_receipts,
        *,
        schedule_revision,
        captures=(),
        admission=None,
        before_commit=None,
        reservation=None,
        dispatch_reservations=None,
        rotation_options=None,
    ):
        # A cancelled carrier stops waiting only after the atomic save drains.
        data = {
            "revision": revision,
            "schedule_revision": schedule_revision,
            "frame": frame.to_data(),
            "receipts": receipts,
            "schedules": rows,
            **preferences,
        }
        if schedule_receipts:
            data["schedule_receipts"] = schedule_receipts
        with_history = getattr(self._store, "async_save_with_history", None)
        fence = None
        if admission is not None:
            admission()
            if with_history is not None:
                fence = CommitFence(admission)

                commit = before_commit

                def claim():
                    try:
                        fence.claim()
                    except ApprovalError:
                        raise ScheduleError("blocked") from None
                    if commit is not None:
                        commit()

                before_commit = claim
        reservation_fields = {"reservation": reservation} if reservation is not None else {}
        if dispatch_reservations is not None:
            reservation_fields["dispatch_reservations"] = dispatch_reservations
        save = asyncio.create_task(
            with_history(data, captures, before_commit=before_commit, **reservation_fields)
            if with_history is not None
            else self._store.async_save(data)
        )
        try:
            await asyncio.shield(save)
        except asyncio.CancelledError:
            if fence is not None:
                fence.retire()
            await save
            raise
        finally:
            if fence is not None:
                fence.retire()
            if save.done() and not save.cancelled() and save.exception() is None:
                self._adopt_startup_visibility(preferences)
                if rotation_options is not None:
                    self._rotation_presentation = (revision, dict(rotation_options))

    async def _load_current(self):
        load = getattr(self._store, "async_load_current", self._store.async_load)
        data = await load()
        if data is None:
            return NoteMessage.blank(), 0, {"visible": True, "favorite": False}
        frame, revision, _, preferences, _ = self.validate_storage(data)
        return frame, revision, preferences

    async def _load(self, *, dispatch=False):
        load = (
            getattr(self._store, "async_load_for_dispatch", self._store.async_load)
            if dispatch
            else self._store.async_load
        )
        data = await load()
        if data is None:
            return NoteMessage.blank(), 0, [], {"visible": True, "favorite": False}, [], [], 0
        return (
            *self.validate_storage(data),
            data.get("schedule_receipts", []),
            self.schedule_revision(data),
        )

    @staticmethod
    def schedule_revision(data):
        """Legacy payloads start at their last shared revision, preserving old receipts."""
        revision = data.get("schedule_revision", data["revision"])
        if type(revision) is not int or not 0 <= revision <= data["revision"]:
            raise ValueError("Invalid Note Schedule revision.")
        return revision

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
        note_scheduling.validate_receipts(
            data.get("schedule_receipts", []), NotePlayground.schedule_revision(data)
        )
        visible, favorite = data.get("visible", True), data.get("favorite", False)
        if type(visible) is not bool or type(favorite) is not bool or (favorite and not visible):
            raise ValueError("Invalid Note preferences.")
        preferences = {"visible": visible, "favorite": favorite}
        hidden_revision = data.get("startup_hidden_revision", 0 if visible else revision)
        if type(hidden_revision) is not int or not 0 <= hidden_revision <= revision:
            raise ValueError("Invalid Note startup visibility revision.")
        if hidden_revision:
            preferences["startup_hidden_revision"] = hidden_revision
        if "profile" in data:
            preferences["profile"] = note_profile(data["profile"])
        _validate_receipts(receipts, revision, frame, preferences)
        return (
            frame,
            revision,
            receipts,
            preferences,
            note_scheduling.validate_rows(data.get("schedules", []), TARGET_ID, visible),
        )
