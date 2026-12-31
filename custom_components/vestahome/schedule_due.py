"""Plan one scheduler observation, then adopt each target's durable outcome."""

from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import datetime

from .domain.connected_scheduling import QuietHoursConsent, automatic_delivery_refusal
from .domain.scheduling import ScheduleError, pause_active, plan_due_slots


@dataclass(frozen=True, slots=True)
class DueDecision:
    """Keep a clock refusal even when the wall clock changes during authorization."""

    due: datetime | None
    started: datetime | None
    refusal: str | None

    def check(self, row, quiet, now, *, check_quiet=True):
        if self.refusal not in (None, "schedule_conflict"):
            return self.refusal
        rechecked = automatic_delivery_refusal(
            row,
            quiet,
            now,
            due=self.due,
            started=self.started,
            consent=QuietHoursConsent.automatic(row),
            check_quiet=check_quiet,
        )
        return rechecked or self.refusal


async def coordinate_due(
    entries,
    observed,
    *,
    started,
    clock,
    admission,
    frame=None,
    review_owned=None,
    connected=None,
    frame_rotation=None,
):
    """Return provider slots only after the reviewed frame window has settled."""
    window = (
        frame.review_scheduled_frame(
            observed, review_active=review_owned is not None, admission=admission
        )
        if frame is not None
        else nullcontext()
    )
    arbitration = (
        frame_rotation.scheduled_note_window() if frame_rotation is not None else nullcontext()
    )
    async with arbitration as rotation, window as review:
        candidates = list(entries)
        frame_ids = set()
        quiet = policy_check = evidence = None
        groups = {}
        blocked_frames = []
        if review is not None:
            rows, evidence, commit = review
            active = [row for row in rows if row["state"] == "active"]
            if review_owned is not None:
                groups, policy_check, quiet = await review_owned(active)
                rows = pause_active(rows, lambda row: row["id"] not in groups)
            elif any(row.get("ownership", {}).get("group") for row in active):
                raise ScheduleError("connected_policy_required")
            frame_ids = {row["id"] for row in rows}
            if evidence is not None:
                frame_ids.intersection_update(row[0] for row in evidence.occurrences)
                evidence.demand_reservations(entries, observed)
            for row in rows:
                if row["id"] not in frame_ids:
                    continue
                if (
                    rotation is not None
                    and row["state"] == "active"
                    and not rotation[0](groups.get(row["id"]))
                ):
                    blocked_frames.append(row)
                else:
                    candidates.append(row)

        admission()
        providers, frames, displaced = [], [], []
        if blocked_frames:
            for slot in plan_due_slots(blocked_frames, observed, clock, started=started):
                frames.extend(
                    (row, DueDecision(due, started, refusal or "schedule_conflict"))
                    for row, due, refusal in slot
                )
        for slot in plan_due_slots(candidates, observed, clock, started=started):
            individual = []
            winner = slot[-1][0] if slot[-1][2] is None else None
            for row, due, refusal in slot:
                decision = DueDecision(due, started, refusal)
                if row["id"] in frame_ids:
                    frames.append((row, decision))
                elif winner is not None and winner["id"] in frame_ids:
                    # A Rotation losing to an exact Board must advance in the
                    # Board transaction, before that winner becomes observable.
                    if evidence is None:
                        raise ScheduleError("stale_note_history_state")
                    execution = None
                    if connected is not None:
                        execution = await connected.execution(row, reviewed_note=frame)
                        if execution is None:
                            raise ScheduleError("target_unavailable")
                    displaced.append((row, execution))
                else:
                    individual.append((row, decision))
            if individual:
                providers.append(individual)

        if review is not None:
            admission()
            dispatched_at = clock()
            outcomes, publications = [], []
            for row, decision in frames:
                refusal = decision.check(row, quiet, dispatched_at)
                if refusal == "busy":
                    raise ScheduleError("busy")
                outcomes.append((row, decision.due, refusal))
                if refusal is None:
                    publications.append((row, decision))

            def check():
                if policy_check is not None:
                    policy_check()
                for _, execution in displaced:
                    if execution is not None:
                        execution.worker_check()
                if publications:
                    now = clock()
                    for row, decision in publications:
                        if refusal := decision.check(row, quiet, now):
                            raise ScheduleError(refusal)

            if evidence is not None:
                from .activity import schedule_misses

                evidence = replace(
                    evidence,
                    displaced=tuple(displaced),
                    settled_at=dispatched_at,
                    on_missed=schedule_misses(frame.activity),
                )
            replacement = rotation[1]() if rotation is not None and publications else None
            if replacement is None:
                await commit(rows, outcomes, dispatched_at, check, evidence)
            else:
                await commit(
                    rows, outcomes, dispatched_at, check, evidence, replacement=replacement
                )

        return providers
