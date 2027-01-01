"""Target journal wire projection and Current transaction adapter."""

import hashlib
from functools import partial

from .domain.assistant_playground import VIRTUAL_NOTE_SCHEDULE_STORE_ID
from .domain.scheduling import ScheduleError


def target_generation(command):
    generation = int(command.get("generation", "0"))
    store = command.get("store_id", VIRTUAL_NOTE_SCHEDULE_STORE_ID)
    if store != VIRTUAL_NOTE_SCHEDULE_STORE_ID or generation >= 2**53:
        raise ScheduleError("invalid_schedule_request")
    return generation


class TargetScheduleJournal:
    """Bind the wire's target generation and exact originals to the Current transaction."""

    def __init__(self, host, access, request, admission):
        self.host, self.access, self.admission = host, access, admission
        self.owner = getattr(host.library, "note_playground", None)
        self.scheduler = host.library.scheduler
        self.collection = request["collection"]
        self.actor = hashlib.sha256(
            f"paired-schedule:{self.collection}:{access.actor.digest.hex()}".encode()
        ).hexdigest()
        self.quiet = None
        self.saver = self.read_source = None

    @classmethod
    def capture(cls, host, access, request, admission):
        if "target_journal" not in request and not request.get("installation"):
            return None
        if (
            request.get("target_journal", VIRTUAL_NOTE_SCHEDULE_STORE_ID)
            != VIRTUAL_NOTE_SCHEDULE_STORE_ID
        ):
            raise ScheduleError("invalid_schedule_request")
        result = cls(host, access, request, admission)
        if result.owner is None or result.scheduler is None or result.scheduler.closed:
            raise ScheduleError("schedules_unavailable")
        target_generation(request.get("change", request))
        return result

    def check(self):
        if (
            self.host.library.note_playground is not self.owner
            or self.host.library.scheduler is not self.scheduler
            or self.scheduler.closed
        ):
            raise ScheduleError("connected_policy_changed")

    async def source(self, identity, frame):
        from .connected_board_savers import capture_from_library

        self.read_source = partial(
            capture_from_library, self.host.connected.repository, self.access, identity, frame
        )
        self.saver = await self.host.connected._call(self.read_source, read=True)

    def verify_source(self):
        if self.read_source is not None and self.read_source() != self.saver:
            raise ScheduleError("publication_changed")

    async def read(self, request, policy):
        self.quiet = policy.quiet
        if request["op"] == "schedules":
            return await self.owner.schedules(snapshot=self.snapshot)
        if request["op"] == "schedule_get":
            return await self.owner.schedule_preview(
                int(request["generation"]), request["id"], snapshot=self.snapshot
            )
        change = request.get("change", {})
        entries = []
        if change.get("op") == "resume":
            entries = await self.owner.schedule_witness(change["id"])
        return dict(
            store_id=VIRTUAL_NOTE_SCHEDULE_STORE_ID,
            entries=entries,
            connected=dict(collection=self.collection),
        )

    def snapshot(self, revision, rows, preferences, *_):
        # Keep the ledger inputs private until the common worker has verified
        # authority. The journal only adapts generation and series identity.
        self.rows = [
            row
            | dict(
                revision=max(1, revision),
                series_id=row.get("series") or row["id"],
                reason=row.get("reason", ""),
            )
            for row in rows
        ]
        return dict(revision=revision, visible=preferences["visible"])

    async def original(self, request):
        result = await self.owner.schedule_original(self.actor, request["operation"])
        return await self.project(result, request["op"]) if result["receipt"] else None

    async def project(self, result, op, timezone=None):
        store = VIRTUAL_NOTE_SCHEDULE_STORE_ID
        response = dict(
            collection=self.collection,
            policy_revision=str(self.access.revision),
            generation=str(result["revision"]),
        )
        if receipt := result.get("receipt"):
            response.update(
                operation_id=receipt["request_id"],
                outcome="committed",
                committed_generation=str(receipt["revision"]),
            )
        if op == "schedule_original":
            return response | dict(store_id=store)
        detail = op == "schedule_get"
        entries = await self.host.project(
            self.access,
            self.rows,
            self.quiet,
            payload=detail,
            timing_edits=True,
            visible=result["visible"],
        )
        for source, entry in zip(self.rows, entries, strict=True):
            del entry["label"]
            entry.setdefault("can_retime", False)
            if not entry["redacted"]:
                entry["frame_fingerprint"] = self.owner.schedule_frame_fingerprint(source)
            elif detail:
                raise ScheduleError("connected_unauthorized")
        response["time_zone"] = timezone
        if detail:
            return response | dict(entry=entries[0])
        target = dict(id=store, name=self.owner.display_name, special_bit="Heart", product="Note")
        return response | dict(
            state="ready",
            store_id=store,
            executor=store,
            targets=[target] if result["visible"] else [],
            entries=entries,
        )

    async def mutate(self, command, now, timezone, authorize, decorate, commit):
        revision = max(1, int(command["generation"]))
        return await self.owner.mutate_schedule(
            command,
            now,
            timezone,
            admission=self.admission,
            operation=(self.actor, command["request_id"]),
            before_commit=commit,
            access=self.access,
            snapshot=self.snapshot,
            authorize=lambda rows: authorize(
                dict(
                    connected=dict(collection=self.collection),
                    entries=[item | {"revision": revision} for item in rows],
                )
            ),
            decorate=decorate,
        )


def target_operation(owner, command, timezone, admission, actor_id, scheduler):
    """Bind native target evidence without issuing work before admission or reservation."""
    if command["op"] == "list":
        return owner.schedules
    if command["op"] == "get":
        return partial(owner.schedule_preview, int(command["generation"]), command["id"])
    if type(actor_id) is not str or not actor_id:
        raise ScheduleError("blocked")
    actor = hashlib.sha256(actor_id.encode()).hexdigest()
    if command["op"] == "original":
        return partial(owner.schedule_original, actor, command["operation"])

    async def mutate():
        return await owner.mutate_schedule(
            command,
            scheduler.clock(),
            timezone,
            admission=admission,
            operation=(actor, command["request_id"]),
        )

    return mutate
