"""Independent virtual Note current state, separate from physical and Flagship targets."""

import asyncio
import hashlib
import hmac
import json
import re
from datetime import UTC, datetime
from uuid import uuid4

from .domain import note_scheduling
from .domain.assistant_playground import VIRTUAL_NOTE_PLAYBACK_TARGET_ID
from .domain.board_settings import identity as area_identity
from .domain.history import NOTE_HISTORY_TARGET, HistoryRecord, HistorySummary, identity
from .domain.library import LibraryError
from .domain.message import NoteMessage, validate_board_frame
from .domain.publication_content import encode as encode_publication
from .domain.scheduling import LIMIT, ScheduleError, definition_payload, pause_active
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
        "published_utc",
        "receipts",
        "visible",
        "favorite",
        "schedules",
        "schedule_receipts",
        "schedule_revision",
        "profile",
        "startup_hidden_revision",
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


def _visibility_fingerprint(visible):
    return hashlib.sha256(b"visibility:true" if visible else b"visibility:false").hexdigest()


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
        } | ({"kind"} if row.get("kind") in ("favorite", "visibility") else set()):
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
        visibility = row.get("kind") == "visibility"
        if visibility and (
            not row["committed"]
            or row["fingerprint"]
            not in {
                _visibility_fingerprint(False),
                _visibility_fingerprint(True),
            }
        ):
            raise ValueError("Invalid Note receipts.")
        if row["committed"]:
            if settled != expected + 1 or settled in commits:
                raise ValueError("Invalid Note receipts.")
            if settled == revision:
                if favorite:
                    fingerprint = _favorite_fingerprint(preferences["favorite"])
                elif visibility:
                    fingerprint = _visibility_fingerprint(preferences["visible"])
                else:
                    fingerprint = hashlib.sha256(frame.to_json().encode()).hexdigest()
                if row["fingerprint"] != fingerprint or favorite and not preferences["visible"]:
                    raise ValueError("Invalid Note receipts.")
            commits.add(settled)


class NotePlayground:
    """Own the persisted frame and serialize revision-checked publications."""

    def __init__(
        self,
        store,
        *,
        activity=None,
        action_provider=None,
        publication_activity=None,
        publication_status=None,
    ):
        self._activity = activity
        self._publication_activity = publication_activity
        self._publication_status = publication_status
        self._action_provider = action_provider
        self._store = store
        self._lock = asyncio.Lock()
        self.visibility_epoch = 0
        self.target_presentation_epoch = 0
        self.startup_visibility_revision = None
        self._rotation_presentation = None
        self.last_observed_at = None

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

    async def snapshot(self):
        """Return one consistent frame and its owner-controlled presentation."""
        async with self._lock:
            frame, revision, preferences = await self._load_current()
            self._adopt_startup_visibility(preferences)
            return self._current_snapshot(frame, revision, preferences)

    async def target_presentation(self):
        """Capture catalog metadata when this target has verified storage."""
        async with self._lock:
            try:
                _, _, preferences = await self._load_current()
            except OSError, ValueError:
                return None
            return (
                self.target_presentation_epoch,
                preferences["visible"],
                preferences.get("profile", {}),
            )

    async def schedules(self, access=None, quiet=None):
        async with self._lock:
            load = getattr(self._store, "async_load_schedule_metadata", None)
            data = await load() if load is not None else None
            metadata = data is not None
            _, _, _, preferences, rows, _, revision = (
                self._review_loaded(data, schedule_metadata=True)
                if metadata
                else await self._load_schedule_read()
            )
            return self._schedule_snapshot(
                revision, rows, preferences, access, quiet, metadata=metadata
            )

    async def native_schedule_visibility(self):
        """Capture the verified visibility epoch without loading Schedule occurrences."""
        async with self._lock:
            _, _, preferences = await self._load_current()
            published = preferences.get("published_utc")
            self.last_observed_at = datetime.fromisoformat(published) if published else None
            return preferences["visible"], self.visibility_epoch

    async def schedule_original(self, actor, request_id):
        """Return commit evidence only for the actor that submitted the schedule change."""
        async with self._lock:
            _, _, _, _, _, receipts, revision = await self._load_schedule_read(
                original=(actor, request_id)
            )
            settled = next(
                (row for row in receipts if (row["actor"], row["id"]) == (actor, request_id)),
                None,
            )
            return {"revision": revision, "receipt": self._schedule_receipt(settled)}

    @staticmethod
    def _schedule_receipt(row):
        return (
            {"request_id": row["id"], "revision": row["committed_revision"]}
            if row is not None
            else None
        )

    async def schedule_preview(self, revision, row_id, access=None, quiet=None):
        """Read one permitted frame at the exact reviewed Schedule revision."""
        async with self._lock:
            _, _, _, preferences, rows, _, current = await self._load_schedule_read(entry=row_id)
            if type(revision) is not int or revision != current:
                raise ScheduleError("stale_schedules")
            row = next((item for item in rows if item["id"] == row_id), None)
            if row is None:
                raise ScheduleError("invalid_note_schedule")
            if note_scheduling.permissions(row, access)["redacted"]:
                raise ScheduleError("connected_unauthorized")
            metadata = (
                self._schedule_snapshot(current, [row], preferences, access, quiet)
                if access is not None
                else {}
            )
            return metadata | {
                "revision": current,
                "row_id": row_id,
                "target_id": TARGET_ID,
                "frame": note_scheduling.board_frame(row).to_data(),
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
        board_saver=None,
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
                (row["actor"], row["id"]) == operation for row in schedule_receipts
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
                        "state": "active",
                        "local": local,
                        "repeat": repeat,
                        "zone": timezone,
                        "target_id": VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                        "message": encode_publication(proposed),
                        "options": {},
                    },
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
                if board_saver is not None:
                    row["board_saver"] = list(board_saver)
                    note_scheduling.validate(row)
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
                    if proposed is not None and encode_publication(proposed) != row["message"]:
                        raise ScheduleError("invalid_schedule_edit")
                    edited = row | {"local": local, "repeat": repeat}
                    note_scheduling.validate(edited)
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
                updated = (
                    [*updated, candidate]
                    if action == "create"
                    else [candidate if item["id"] == candidate["id"] else item for item in rows]
                )
            settled = None
            schedule_revision += 1
            if operation is not None:
                actor, request_id = operation
                settled = {
                    "id": request_id,
                    "actor": actor,
                    "outcome": "committed",
                    "committed_revision": schedule_revision,
                }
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

    async def dispatch_schedules(self, now, *, started=None, review_owned=None, admission=None):
        """Commit due virtual occurrences and the resulting frame together."""
        async with self._lock:
            if admission is not None:
                admission()
            load_due = getattr(self._store, "async_load_for_dispatch", None)
            if load_due is None:
                data, due = await self._store.async_load(), None
            else:
                data, due = await load_due(now, review_active=review_owned is not None)
            (
                frame,
                current,
                receipts,
                preferences,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = self._review_loaded(data)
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
            next_frame, updated = note_scheduling.settle(
                dispatch_rows,
                frame,
                now,
                started,
                published=published,
                candidates=None if due is None else {row[0] for row in due.occurrences},
                rotation_reservations=() if due is None else due.rotation_reservations,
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
                        self._capture(
                            value,
                            now,
                            schedule_creator_actor(row) or ASSISTANT_ACTOR,
                            tuple(row["board_saver"]) if "board_saver" in row else None,
                        )
                        for row, value in published
                    ),
                    dispatch_due=due,
                    admission=admission,
                    before_commit=before_commit,
                    activity_source="schedule",
                )
                for _ in published:
                    self._notify_publication("published", source="schedule")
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

    def _schedule_snapshot(
        self, revision, rows, preferences, access, quiet=None, *, metadata=False
    ):
        entries = []
        for row in rows:
            permissions = note_scheduling.permissions(row, access)
            fields = (
                "id",
                "local",
                "repeat",
                "zone",
                "state",
                "series",
            )
            if not permissions["redacted"]:
                fields += ("clock_gap", "schedule_conflict", "quiet_blocked")
            summary = {"target": TARGET_ID, "product": "Note"} | {
                key: row[key] for key in fields if key in row
            }
            if not permissions["redacted"]:
                definition_id = (
                    row["definition_id"]
                    if metadata
                    else hashlib.sha256(
                        definition_payload(
                            {key: row[key] for key in ("message", "options")}
                        ).encode()
                    ).hexdigest()
                )
                summary["frame_fingerprint"] = self._schedule_frame_fingerprint(
                    row["id"], definition_id
                )
            if quiet is not None:
                summary.update(note_scheduling.quiet_status(row, quiet, metadata=metadata))
            entries.append(summary | permissions)
        return {
            "target_id": TARGET_ID,
            "visible": preferences["visible"],
            "revision": revision,
            "entries": entries,
        }

    @staticmethod
    def _schedule_frame_fingerprint(row_id, definition_id):
        """Prove equal captured content without exposing its durable identity."""
        canonical = json.dumps((row_id, definition_id), separators=(",", ":")).encode()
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
        visibility_original=None,
        before_commit=None,
        startup_clear=None,
    ):
        """Use absolute changes and reject stale or hidden-favorite requests."""
        if (
            type(revision) is not int
            or sum(value is not None for value in (visible, favorite, profile)) != 1
            or any(value is not None and type(value) is not bool for value in (visible, favorite))
            or startup_clear is not None
            and (visible is not False or not hasattr(self._store, "async_save_with_history"))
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
            original = (
                await self._original(visibility_original, receipts, current, frame, previous)
                if visibility_original is not None
                else None
            )
            if visibility_original is not None and admission is not None:
                admission()
            if visibility_original is not None and (
                visible is None
                or visible == previous["visible"]
                or before_commit is None
                or not hasattr(self._store, "async_save_with_history")
                or original is not None
            ):
                return self._snapshot(frame, current, previous) | {"committed": False}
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
                receipt = (
                    {
                        "owner": list(visibility_original),
                        "expected": revision,
                        "revision": current,
                        "committed": True,
                        "fingerprint": _visibility_fingerprint(visible),
                        "kind": "visibility",
                    }
                    if visibility_original is not None
                    else None
                )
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
                    before_commit=before_commit,
                    startup_clear=startup_clear,
                    original=receipt,
                    visibility_changed=updated["visible"] != previous["visible"],
                    profile_changed=updated.get("profile") != previous.get("profile"),
                )
            return self._snapshot(frame, current, updated) | {"committed": True}

    def _adopt_startup_visibility(self, preferences):
        self.startup_visibility_revision = (
            preferences.get("startup_hidden_revision", 0) if preferences["visible"] else None
        )

    @staticmethod
    def _preferences(previous, visible, favorite):
        if visible is not None:
            return previous | {
                "visible": visible,
                "favorite": visible and previous["favorite"],
            }
        return previous | {"favorite": favorite}

    async def review_visibility(self, owner, admission):
        """Read visibility and one exact retained result under the preference lock."""
        async with self._lock:
            current = getattr(self._store, "async_load_current", None)
            frame, revision, receipts, preferences, _, _, _ = (
                self._review_loaded(await current()) if current is not None else await self._load()
            )
            admission()
            original = await self._original(owner, receipts, revision, frame, preferences)
            admission()
            if original is not None and original.get("kind") != "visibility":
                raise ValueError("Note operation identity was already used.")
            settled = (
                None
                if original is None
                else original["fingerprint"] == _visibility_fingerprint(True)
            )
            return revision, preferences["visible"], settled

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
        permit_original=None,
    ):
        """Settle or recover one exact actor-bound publication or preference change."""
        if type(actor) is not str or _DIGEST.fullmatch(actor) is None:
            raise ValueError("Invalid Note actor.")
        async with self._lock:
            op = request["op"]
            current = (
                getattr(self._store, "async_load_current", None)
                if op in {"publish_original", "board_settings_original"}
                else None
            )
            (
                frame,
                revision,
                receipts,
                preferences,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = self._review_loaded(await current()) if current is not None else await self._load()
            await check()
            operation = request["operation"]
            owner = (actor, request["collection"], operation)
            original = await self._original(owner, receipts, revision, frame, preferences)
            await check()
            favorite = op in {"board_settings_update", "board_settings_original"}
            if original is not None and original.get("kind") != ("favorite" if favorite else None):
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
                if permit_original is not None and (expected != revision or original is not None):
                    raise LibraryError("publication_changed")
                if original is not None:
                    if (original["fingerprint"], original["expected"]) != (
                        fingerprint,
                        expected,
                    ):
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
                        receipts,
                        preferences,
                        rows,
                        schedule_receipts,
                        schedule_revision=schedule_revision,
                        captures=captures,
                        before_commit=before_commit,
                        admission=admission,
                        rotation_options=rotation_options if captures else None,
                        activity_source=activity_source,
                        original=original if permit_original is None else None,
                        permit_original=permit_original,
                    )
                    if captures:
                        from .activity import publication_activity_kind
                        from .publication_scope import ROTATION_DELIVERY

                        def notify():
                            kind = publication_activity_kind("published", activity_source)
                            self._notify_publication(
                                kind, source=activity_source, context=activity_context
                            )

                        delivery = ROTATION_DELIVERY.get()
                        if delivery is None:
                            notify()
                        else:
                            delivery.defer(notify)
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

    async def _original(self, owner, receipts, revision, frame, preferences):
        read = getattr(self._store, "async_read_original", None)
        if read is None:
            return next((row for row in receipts if tuple(row["owner"]) == owner), None)
        original = await read(owner)
        if original is not None:
            _validate_receipts([original], revision, frame, preferences)
        return original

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

    def _notify_publication(self, kind, **details):
        if self._publication_activity is None:
            self.activity(kind, **details)
        elif self._publication_status is not None:
            self._publication_status()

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
        dispatch_due=None,
        rotation_options=None,
        activity_source=None,
        visibility_changed=False,
        profile_changed=False,
        startup_clear=None,
        original=None,
        permit_original=None,
    ):
        # A cancelled carrier stops waiting only after the atomic save drains.
        if captures:
            preferences = {
                **preferences,
                "published_utc": captures[-1].summary.published_utc,
            }
        from .publication_scope import ROTATION_DELIVERY, ROTATION_SLOT

        delivery = ROTATION_DELIVERY.get()
        actions, captured_actions = self._capture_actions(captures)
        history_captures = () if ROTATION_SLOT.get() else captures
        activity = (
            tuple(
                (record.summary.identity, event)
                for record in history_captures
                if (event := self._publication_activity(activity_source)) is not None
            )
            if self._publication_activity is not None
            else ()
        )
        data = {
            "revision": revision,
            "schedule_revision": schedule_revision,
            "frame": frame.to_data(),
            "schedules": rows,
            **preferences,
        }
        if schedule_receipts:
            data["schedule_receipts"] = schedule_receipts
        with_history = getattr(self._store, "async_save_with_history", None)
        if permit_original is not None and with_history is None:
            raise LibraryError("publication_target_unavailable")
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
        if hasattr(self._store, "async_read_original"):
            if original is not None:
                reservation_fields["original"] = original
        else:
            data["receipts"] = (
                receipts if original is None else [*receipts, original][-MAX_RECEIPTS:]
            )
        if activity:
            reservation_fields["activity"] = activity
        if permit_original is not None:
            reservation_fields["permit_original"] = permit_original
        if dispatch_due is not None:
            reservation_fields["dispatch_due"] = dispatch_due
        if startup_clear is not None:
            reservation_fields["startup_clear"] = startup_clear
        if captures and delivery is not None and delivery.settlement is not None:
            reservation_fields["rotation"] = delivery.settlement
        save = asyncio.create_task(
            with_history(
                data,
                history_captures,
                before_commit=before_commit,
                **reservation_fields,
            )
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
                if visibility_changed:
                    self.visibility_epoch += 1
                if visibility_changed or profile_changed:
                    self.target_presentation_epoch += 1
                if rotation_options is not None:
                    self._rotation_presentation = (revision, dict(rotation_options))
                if captures:
                    self.last_observed_at = datetime.fromisoformat(preferences["published_utc"])

                def notify_actions():
                    for captured in captured_actions:
                        try:
                            actions.acknowledged(captured)
                        except Exception:
                            # A follow-up cannot change the durable publication outcome.
                            pass

                if captured_actions:
                    if delivery is None:
                        notify_actions()
                    else:
                        delivery.defer(notify_actions)

    def _capture_actions(self, records):
        if records and self._action_provider is not None:
            try:
                actions = self._action_provider()
                if actions is not None:
                    return actions, tuple(
                        actions.capture(
                            TARGET_ID,
                            record.summary.identity,
                            publisher=record.actor_id,
                        )
                        for record in records
                    )
            except Exception:
                # Keep optional action admission outside the publication contract.
                pass
        return None, ()

    async def _load_current(self):
        load = getattr(self._store, "async_load_current", self._store.async_load)
        data = await load()
        if data is None:
            return NoteMessage.blank(), 0, {"visible": True, "favorite": False}
        frame, revision, _, preferences, _ = self.validate_storage(data)
        return frame, revision, preferences

    async def _load(self):
        return self._review_loaded(await self._store.async_load())

    async def _load_schedule_read(self, *, entry=None, original=None):
        load = getattr(self._store, "async_load_schedule_read", None)
        if load is None:
            return await self._load()
        return self._review_loaded(await load(entry=entry, original=original))

    def _review_loaded(self, data, *, schedule_metadata=False):
        if data is None:
            return (
                NoteMessage.blank(),
                0,
                [],
                {"visible": True, "favorite": False},
                [],
                [],
                0,
            )
        return (
            *self.validate_storage(data, schedule_metadata=schedule_metadata),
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
    def validate_storage(data, *, schedule_metadata=False):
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
        if "published_utc" in data:
            published = data["published_utc"]
            if type(published) is not str or len(published) > 32 or not published.endswith("Z"):
                raise ValueError("Invalid Note publication time.")
            instant = datetime.fromisoformat(published)
            if instant.isoformat().replace("+00:00", "Z") != published:
                raise ValueError("Invalid Note publication time.")
            preferences["published_utc"] = published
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
            note_scheduling.validate_rows(
                data.get("schedules", []),
                visible,
                metadata=schedule_metadata,
            ),
        )
