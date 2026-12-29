"""Independent virtual Note current state, separate from physical and Flagship targets."""

import asyncio
import hashlib
import hmac
import json
import re
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import uuid4

from .domain import note_scheduling
from .domain.assistant_playground import (
    ASSISTANT_PLAYGROUND_NOTE_NAME,
    VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
)
from .domain.board_settings import identity as area_identity
from .domain.connected_scheduling import (
    pause_revoked,
    quiet_status,
    reauthorize,
    require_change,
    reviewed_ownership,
    schedule_permissions,
)
from .domain.history import NOTE_HISTORY_TARGET, HistoryRecord, HistorySummary
from .domain.library import LibraryError
from .domain.message import NoteMessage, validate_board_frame
from .domain.publication_content import encode as encode_publication
from .domain.scheduling import (
    ScheduleError,
    definition_payload,
    demand_reservation,
    pause_active,
    require_dispatchable,
    require_reviewed_zone,
    reservation_transition,
)
from .gateway_approvals import ApprovalError
from .gateway_commit_fence import CommitFence
from .publication_author import ASSISTANT_ACTOR, schedule_creator_actor
from .publication_originals import command_fingerprint
from .revision_originals import document as revision_document

TARGET_ID = NOTE_HISTORY_TARGET
STORAGE_KEY = "vestahome.note_playground"
VISIBILITY_SIGNAL = "vestahome_note_playground_visibility"
MAX_SCHEDULE_RECEIPTS = 256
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


def _visibility_fingerprint(visible):
    return hashlib.sha256(b"visibility:true" if visible else b"visibility:false").hexdigest()


def _validate_original(row, revision, frame, preferences, owner=None):
    """Check one retained original against the reviewed owner and Current."""
    settings = isinstance(row, dict) and "kind" in row
    revision_document(row, settings=settings)
    if (owner is not None and tuple(row["owner"]) != tuple(owner)) or row["revision"] > revision:
        raise ValueError("Invalid Note original.")
    if settings and row["fingerprint"] not in {
        _visibility_fingerprint(False),
        _visibility_fingerprint(True),
    }:
        raise ValueError("Invalid Note visibility original.")
    if row["committed"] and row["revision"] == revision:
        fingerprint = (
            _visibility_fingerprint(preferences["visible"])
            if settings
            else hashlib.sha256(frame.to_json().encode()).hexdigest()
        )
        # Current proves the frame alone. The command also binds the reviewed
        # transition, which is not persisted as part of the displayed frame.
        if row["fingerprint" if settings else "frame_fingerprint"] != fingerprint:
            raise ValueError("Invalid Note original.")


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
        from .activity import BoardObservation

        self._activity = activity
        self.observation = BoardObservation(self.activity)
        self._publication_activity = publication_activity
        self._publication_status = publication_status
        self._action_provider = action_provider
        self._store = store
        self._lock = asyncio.Lock()
        self.visibility_epoch = 0
        self.target_presentation_epoch = 0
        self.current_revision = None
        self.native_area = None
        self.native_name = None
        self.startup_visibility_revision = None
        self._rotation_presentation = None
        self.last_observed_at = None

    @property
    def display_name(self):
        return (
            self.native_name() if self.native_name is not None else ASSISTANT_PLAYGROUND_NOTE_NAME
        )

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

    async def snapshot(self, *, refresh=None):
        """Only explicitly admitted refreshes may advance the observation baseline."""
        async with self._lock:
            frame, revision, preferences = await self._load_current()
            self._adopt_startup_visibility(preferences)
            self.current_revision = revision
            result = self._current_snapshot(frame, revision, preferences)
            if refresh is not None and result["visible"]:
                refresh()
                self.observation.observed(frame)
            return result

    async def settings_snapshot(self):
        """Read reviewed target metadata without coupling Settings to a frame."""
        async with self._lock:
            preferences = await self._store.async_load_preferences()
            revision = preferences["revision"]
            self._adopt_startup_visibility(preferences)
            return {
                "target_id": TARGET_ID,
                "revision": revision,
                "visible": preferences["visible"],
                "profile": self._profile(preferences),
            }

    def _profile(self, preferences):
        profile = preferences.get("profile", {"appearance": "Black", "area_id": None})
        return (
            profile | {"area_id": self.native_area()} if self.native_area is not None else profile
        )

    async def target_presentation(self):
        """Capture preferences only. Both Playground rooms come from one native snapshot."""
        async with self._lock:
            try:
                preferences = await self._store.async_load_preferences()
            except OSError, ValueError:
                return None
            return (
                self.target_presentation_epoch,
                preferences["visible"],
                preferences.get("profile", {}).get("appearance", "Black"),
            )

    async def schedules(self, access=None, quiet=None):
        async with self._lock:
            _, _, preferences, rows, _, revision = await self._load_schedule_read(metadata=True)
            return self._schedule_snapshot(
                revision, rows, preferences, access, quiet, metadata=True
            )

    async def pause_revoked_schedules(self, roles, admission, before_commit):
        """A request can arrive before the next dispatch review. Preserve its revision fence."""
        async with self._lock:
            _, _, _, metadata, _, _ = await self._load_schedule_read(metadata=True)
            if pause_revoked(metadata, roles) == metadata:
                return
            frame, current, preferences, rows, receipts, revision = await self._load()
            updated = pause_revoked(rows, roles)
            if updated != rows:
                await self._save(
                    frame,
                    current + 1,
                    preferences,
                    updated,
                    receipts,
                    schedule_revision=revision + 1,
                    admission=admission,
                    before_commit=before_commit,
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
            _, _, _, _, receipts, revision = await self._load_schedule_read(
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
            _, _, preferences, rows, _, current = await self._load_schedule_read(entry=row_id)
            if type(revision) is not int or revision != current:
                raise ScheduleError("stale_schedules")
            row = next((item for item in rows if item["id"] == row_id), None)
            if row is None:
                raise ScheduleError("invalid_note_schedule")
            _, permissions = schedule_permissions(access, row)
            if permissions["redacted"]:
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
        saved_board_id=None,
    ):
        """Admit a typed edit under the same serialization as visibility and publication."""
        async with self._lock:
            (
                frame,
                current,
                preferences,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = self._review_loaded(
                await self._store.async_load_schedule_edit(row_id, operation),
                schedule_metadata=True,
            )
            if operation is not None:
                for receipt in schedule_receipts:
                    if (receipt["actor"], receipt["id"]) != operation:
                        continue
                    if action != "reauthorize":
                        raise ScheduleError("schedule_action_pending")
                    # This closed command has exactly one variable argument beyond
                    # the actor, operation and parent generation: the occurrence.
                    if (
                        confirmed is not True
                        or receipt.get("reauthorized") != row_id
                        or receipt["committed_revision"] != revision + 1
                    ):
                        raise ScheduleError("schedule_operation_reused")
                    result = self._schedule_snapshot(
                        schedule_revision, rows, preferences, access, quiet
                    )
                    return result | {"receipt": self._schedule_receipt(receipt)}
            if revision != schedule_revision:
                raise ScheduleError("stale_schedules")
            if (
                action not in ("delete", "delete_selected", "reauthorize")
                and not preferences["visible"]
            ):
                raise ScheduleError("note_schedule_hidden")
            candidate = None
            published = ()
            if action == "create":
                if (
                    type(proposed) is not NoteMessage
                    or row_id is not None
                    and any(row["id"] == row_id for row in rows)
                ):
                    raise ScheduleError("invalid_note_schedule")
                row = note_scheduling.validate(
                    {
                        "id": row_id or str(uuid4()),
                        **reservation_transition(None, local, timezone, now, prefix="note_"),
                        "repeat": repeat,
                        "zone": timezone,
                        "target_id": VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                        "message": encode_publication(proposed),
                        "options": {},
                    },
                )
                if access is None and private:
                    raise ScheduleError("connected_unauthorized")
                if board_saver is not None:
                    row["board_saver"] = list(board_saver)
                    if saved_board_id is not None:
                        row["saved_board_id"] = saved_board_id
                    note_scheduling.validate(row)
                candidate, updated = row, rows
            elif action == "publish_now":
                if access is not None or not confirmed or operation is None or admission is None:
                    raise ScheduleError("blocked")
                row = next((item for item in rows if item["id"] == row_id), None)
                if row is None:
                    raise ScheduleError("stale_schedules")
                if "ownership" in row:
                    raise ScheduleError("connected_policy_required")
                require_dispatchable(row, manual=True)
                # A local virtual frame has no physical handoff. Consume the
                # occurrence, Current, History and exact original in one commit.
                frame, updated, published = note_scheduling.settle(
                    rows, frame, now, [(row, None, None)]
                )
            elif action == "delete_selected":
                if not row_ids or not row_ids.issubset({row["id"] for row in rows}):
                    raise ScheduleError("invalid_note_schedule")
                for row in rows:
                    if row["id"] in row_ids:
                        require_change(access, row, action)
                updated = [row for row in rows if row["id"] not in row_ids]
            elif action == "reauthorize":
                row = next((item for item in rows if item["id"] == row_id), None)
                if row is None:
                    raise ScheduleError("schedule_missing")
                approved = reauthorize(access, row, confirmed)
                updated = [item | {"ownership": approved} if item is row else item for item in rows]
            else:
                row = next((item for item in rows if item["id"] == row_id), None)
                if row is None or action not in ("resume", "delete", "edit", "retime"):
                    raise ScheduleError("invalid_note_schedule")
                require_change(access, row, action)
                updated = [item for item in rows if item is not row]
                if action == "resume":
                    if access is not None:
                        require_reviewed_zone(row, timezone)
                    candidate = row | reservation_transition(
                        row, local, timezone, now, resume=True, prefix="note_"
                    )
                elif action in ("edit", "retime"):
                    transition = reservation_transition(row, local, timezone, now, prefix="note_")
                    if proposed is not None and encode_publication(proposed) != row["message"]:
                        raise ScheduleError("invalid_schedule_edit")
                    edited = row | transition | {"repeat": repeat, "zone": timezone}
                    if row["state"] == "missed":
                        del edited["series"], edited["reason"]
                    note_scheduling.validate(edited)
                    candidate = edited
            if candidate is not None:
                if access is not None:
                    candidate["ownership"] = reviewed_ownership(
                        access, candidate, action, quiet, confirmed, private=private
                    )
                demand_reservation(candidate, updated, prefix="note_")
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
                if action == "reauthorize":
                    settled["reauthorized"] = row_id
                schedule_receipts = [*schedule_receipts, settled][-MAX_SCHEDULE_RECEIPTS:]
                note_scheduling.validate_receipts(schedule_receipts, schedule_revision)
            await self._save(
                frame,
                current + 1,
                preferences,
                updated,
                schedule_receipts,
                schedule_revision=schedule_revision,
                admission=admission,
                before_commit=before_commit,
                reservation=candidate,
                captures=self._scheduled_captures(published, now),
                require_clear_rotation=bool(published),
                activity_source="schedule" if published else None,
            )
            result = self._schedule_snapshot(schedule_revision, updated, preferences, access, quiet)
            if published:
                self._notify_publication("published", source="schedule")
                result["publication_outcome"] = "published"
            return result | {"receipt": self._schedule_receipt(settled)} if settled else result

    def _scheduled_captures(self, published, dispatched_at):
        return tuple(
            self._capture(
                value,
                dispatched_at,
                schedule_creator_actor(row) or ASSISTANT_ACTOR,
                tuple(row["board_saver"]) if "board_saver" in row else None,
                name=self.display_name,
            )
            for row, value in published
        )

    @asynccontextmanager
    async def review_scheduled_frame(self, observed, *, review_active, admission):
        """Hold the exact Current review through the coordinator's atomic settlement."""
        async with self._lock:
            admission()
            data, evidence = await self._store.async_load_for_dispatch(
                observed, review_active=review_active
            )
            (
                frame,
                current,
                preferences,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = self._review_loaded(data)
            if not preferences["visible"] or not rows:
                yield None
                return

            async def commit(active, decisions, dispatched_at, check, due, *, replacement=None):
                next_frame, updated, published = note_scheduling.settle(
                    active, frame, dispatched_at, decisions
                )
                if next_frame == frame and updated == rows:
                    return
                await self._save(
                    next_frame,
                    current + 1,
                    preferences,
                    updated,
                    schedule_receipts,
                    schedule_revision=schedule_revision + 1,
                    captures=self._scheduled_captures(published, dispatched_at),
                    dispatch_due=due,
                    replacement=replacement,
                    require_clear_rotation=bool(published),
                    admission=admission,
                    before_commit=check,
                    activity_source="schedule",
                )
                for _ in published:
                    self._notify_publication("published", source="schedule")
                previous_misses = {row["id"] for row in rows if row["state"] == "missed"}
                for row in updated:
                    if row["state"] == "missed" and row["id"] not in previous_misses:
                        self.activity("schedule_skipped", source="schedule", reason=row["reason"])

            yield rows, evidence, commit

    def _schedule_snapshot(
        self, revision, rows, preferences, access, quiet=None, *, metadata=False
    ):
        entries = []
        for row in rows:
            _, permissions = schedule_permissions(access, row, visible=preferences["visible"])
            fields = (
                "id",
                "local",
                "repeat",
                "zone",
                "state",
                "series",
            )
            if not permissions["redacted"]:
                fields += ("reason",)
                if access is not None:
                    # Only the connected projection consumes these internal references.
                    fields += ("ownership", "board_saver")
            summary = {"target": TARGET_ID, "product": "Note"} | {
                key: row[key] for key in fields if key in row
            }
            if not permissions["redacted"]:
                definition_id = (
                    row["definition_id"]
                    if metadata or "definition_id" in row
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
                summary.update(
                    quiet_status(row, quiet, metadata=metadata or "definition_id" in row)
                )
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
        admission=None,
        visibility_original=None,
        before_commit=None,
        startup_clear=None,
    ):
        """Apply a reviewed visibility change under the target lock."""
        if (
            type(revision) is not int
            or type(visible) is not bool
            or startup_clear is not None
            and visible is not False
        ):
            raise ValueError("Invalid Note preferences.")
        async with self._lock:
            (
                frame,
                current,
                previous,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = await self._load()
            if admission is not None:
                admission()
            original = (
                await self._original(visibility_original, current, frame, previous)
                if visibility_original is not None
                else None
            )
            if visibility_original is not None and admission is not None:
                admission()
            if visibility_original is not None and (
                visible == previous["visible"] or before_commit is None or original is not None
            ):
                return self._snapshot(frame, current, previous) | {"committed": False}
            if revision != current:
                return self._snapshot(frame, current, previous) | {"committed": False}
            updated = previous | {"visible": visible}
            if visible is False:
                if previous["visible"]:
                    updated["startup_hidden_revision"] = current + 1
                rows = pause_active(rows, lambda _row: True)
            if updated != previous:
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
                    updated,
                    rows,
                    schedule_receipts,
                    schedule_revision=schedule_revision
                    + (updated["visible"] != previous["visible"]),
                    admission=admission,
                    before_commit=before_commit,
                    startup_clear=startup_clear,
                    original=receipt,
                    visibility_changed=updated["visible"] != previous["visible"],
                )
            return self._snapshot(frame, current, updated) | {"committed": True}

    def _adopt_startup_visibility(self, preferences):
        self.startup_visibility_revision = (
            preferences.get("startup_hidden_revision", 0) if preferences["visible"] else None
        )

    async def review_visibility(self, owner, admission):
        """Read visibility and one exact retained result under the preference lock."""
        async with self._lock:
            (_, revision, preferences, _, _, _), original, _ = await self._review_original(owner)
            admission()
            if original is not None and original.get("kind") != "visibility":
                raise ValueError("Note operation identity was already used.")
            settled = (
                None
                if original is None
                else original["fingerprint"] == _visibility_fingerprint(True)
            )
            return revision, preferences["visible"], settled

    async def _review_original(self, owner):
        current, original = await self._store.async_read_current_original(owner)
        loaded = self._review_loaded(current)
        if original is not None:
            frame, revision, preferences, *_ = loaded
            _validate_original(original, revision, frame, preferences, owner)
        return loaded, original, current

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
        replacement=None,
        require_clear_rotation=False,
    ):
        """Settle or recover one exact actor-bound publication."""
        if type(actor) is not str or _DIGEST.fullmatch(actor) is None:
            raise ValueError("Invalid Note actor.")
        async with self._lock:
            op = request["op"]
            operation = request["operation"]
            owner = (actor, request["collection"], operation)
            if op not in {"publish_execute", "publish_original"}:
                raise ValueError("Invalid Note operation.")
            # The write rechecks this same Current and target lineage. Neither a
            # manual publication nor a Rotation slot changes Schedule rows.
            await check()
            loaded, original, publication_base = await self._review_original(owner)
            (
                frame,
                revision,
                preferences,
                rows,
                schedule_receipts,
                schedule_revision,
            ) = loaded
            await check()
            if original is not None and "kind" in original:
                raise ValueError("Note operation identity was already used.")
            if op == "publish_execute":
                proposed = request["frame"]
                if (
                    not isinstance(proposed, NoteMessage)
                    or type(request["revision"]) is not int
                    or request["revision"] < 0
                ):
                    raise ValueError("Invalid Note change.")
                expected = request["revision"]
                if permit_original is not None and (expected != revision or original is not None):
                    raise LibraryError("publication_changed")
                # A paired permit already binds its reviewed source and options.
                fingerprint = (
                    permit_original[1]["fingerprint"]
                    if permit_original is not None
                    else command_fingerprint(
                        VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
                        proposed,
                        rotation_options,
                        revision=expected,
                    )
                )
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
                        frame = proposed
                        captures = (
                            self._capture(
                                frame, datetime.now(UTC), publisher, saver, name=self.display_name
                            ),
                        )
                        revision += 1
                    original = {
                        "owner": list(owner),
                        "fingerprint": fingerprint,
                        "frame_fingerprint": hashlib.sha256(
                            proposed.to_json().encode()
                        ).hexdigest(),
                        "expected": expected,
                        "revision": revision,
                        "committed": committed,
                    }
                    await self._save(
                        frame,
                        revision,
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
                        publication_base=publication_base,
                        replacement=replacement if captures else None,
                        require_clear_rotation=require_clear_rotation and bool(captures),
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

    async def _original(self, owner, revision, frame, preferences):
        original = await self._store.async_read_original(owner)
        if original is not None:
            _validate_original(original, revision, frame, preferences, owner)
        return original

    def _current_snapshot(self, frame, revision, preferences):
        result = self._snapshot(frame, revision, preferences)
        hint = self._rotation_presentation
        if preferences["visible"] and hint is not None and hint[0] == revision:
            result["rotation_transition"] = dict(hint[1])
        return result

    def _snapshot(self, frame, revision, preferences):
        result = {
            "target_id": TARGET_ID,
            "frame": frame.to_data(),
            "revision": revision,
            "visible": preferences["visible"],
        }
        if "profile" in preferences or self.native_area is not None:
            result["profile"] = self._profile(preferences)
        return result

    @staticmethod
    def _capture(frame, at, publisher=None, saver=None, *, name=ASSISTANT_PLAYGROUND_NOTE_NAME):
        # History has a shorter portable name limit than Board Settings.
        if len(name.encode("utf-16-le")) > 160:
            name = ASSISTANT_PLAYGROUND_NOTE_NAME
        return HistoryRecord(
            HistorySummary(
                str(uuid4()),
                TARGET_ID,
                name,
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
        startup_clear=None,
        original=None,
        permit_original=None,
        replacement=None,
        require_clear_rotation=False,
        publication_base=None,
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
        if captures and delivery is not None and delivery.settlement is not None:
            # A duplicate slot rolls back Current in the same transaction. The
            # keyed slot is the original, even if the reply is lost after commit.
            if not delivery.settlement.virtual or permit_original:
                raise LibraryError("rotation_execution_changed")
            original = None
        if replacement is None and require_clear_rotation:
            # A detached Rotation owner must not leave an older run eligible to send.
            from .rotation_run_records import RotationReplacement

            replacement = RotationReplacement(VIRTUAL_NOTE_PLAYBACK_TARGET_ID, None)
        fence = None
        if admission is not None:
            admission()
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
        if publication_base is not None:
            reservation_fields["publication_base"] = publication_base
        if original is not None:
            reservation_fields["original"] = original
        if activity:
            reservation_fields["activity"] = activity
        if permit_original is not None:
            reservation_fields["permit_original"] = permit_original
        if replacement is not None:
            reservation_fields["replacement"] = replacement
        if dispatch_due is not None:
            reservation_fields["dispatch_due"] = dispatch_due
        if startup_clear is not None:
            reservation_fields["startup_clear"] = startup_clear
        if captures and delivery is not None and delivery.settlement is not None:
            reservation_fields["rotation"] = delivery.settlement
        from .publication_scope import drain_publication_task

        save = asyncio.create_task(
            self._store.async_save_with_history(
                data,
                history_captures,
                before_commit=before_commit,
                **reservation_fields,
            )
        )
        try:
            await drain_publication_task(save, retire=fence.retire if fence is not None else None)
        finally:
            if fence is not None:
                fence.retire()
            if save.done() and not save.cancelled() and save.exception() is None:
                self._adopt_startup_visibility(preferences)
                self.current_revision = revision
                if visibility_changed:
                    self.visibility_epoch += 1
                    self.target_presentation_epoch += 1
                if rotation_options is not None:
                    self._rotation_presentation = (revision, dict(rotation_options))
                if captures:
                    self.observation.acknowledged(frame)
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
        data = await self._store.async_load_current()
        if data is None:
            return NoteMessage.blank(), 0, {"visible": True}
        frame, revision, preferences, _ = self.validate_storage(data)
        return frame, revision, preferences

    async def _load(self):
        return self._review_loaded(await self._store.async_load())

    async def _load_schedule_read(self, *, entry=None, original=None, metadata=False):
        data = await self._store.async_load_schedule_read(
            entry=entry, original=original, metadata=metadata
        )
        return self._review_loaded(data, schedule_metadata=metadata)

    def _review_loaded(self, data, *, schedule_metadata=False):
        if data is None:
            return (
                NoteMessage.blank(),
                0,
                {"visible": True},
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
        revision = data.get("schedule_revision")
        if type(revision) is not int or not 0 <= revision <= data["revision"]:
            raise ValueError("Invalid Note Schedule revision.")
        return revision

    @staticmethod
    def validate_storage(data, *, schedule_metadata=False, original=None):
        """Admit a persisted Note payload through the same checks as the live owner."""
        if type(data) is not dict:
            raise ValueError("Invalid Note storage.")
        revision = data.get("revision")
        if type(revision) is not int or revision < 0:
            raise ValueError("Invalid Note storage revision.")
        if "receipts" in data:
            raise ValueError("Invalid Note storage.")
        frame = validate_board_frame("Note", data.get("frame"))
        note_scheduling.validate_receipts(
            data.get("schedule_receipts", []), NotePlayground.schedule_revision(data)
        )
        visible = data.get("visible", True)
        if type(visible) is not bool:
            raise ValueError("Invalid Note preferences.")
        preferences = {"visible": visible}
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
        if original is not None:
            _validate_original(original, revision, frame, preferences)
        return (
            frame,
            revision,
            preferences,
            note_scheduling.validate_rows(
                data.get("schedules", []),
                visible,
                metadata=schedule_metadata,
            ),
        )
