"""Drive the production coordinator at a fixed instant without starting device slots."""

from custom_components.vestahome.schedule_due import coordinate_due


async def review_due(frame, observed, *, entries=(), started=None, clock=None, review_owned=None):
    return await coordinate_due(
        entries,
        observed,
        started=started,
        clock=clock if clock is not None else lambda: observed,
        admission=lambda: None,
        frame=frame,
        review_owned=review_owned,
    )


async def target_change(
    owner,
    generation,
    action,
    now,
    *,
    row_id=None,
    local=None,
    repeat=None,
    timezone=None,
    proposed=None,
    confirmed=False,
    **context,
):
    """Build a journal command from the fixture's synthetic occurrence and clock."""
    from uuid import uuid4

    from custom_components.vestahome.domain.assistant_playground import (
        VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
    )

    command = dict(op=action, generation=str(generation), id=row_id or str(uuid4()))
    if action in ("create", "edit"):
        message = (
            proposed.to_data()
            if proposed
            else (await owner.schedule_preview(generation, row_id))["frame"]
        )
        command["definition"] = dict(
            target_id=VIRTUAL_NOTE_PLAYBACK_TARGET_ID,
            message=message,
            local=local,
            repeat=repeat,
            options={},
        )
    elif action == "retime":
        command["timing"] = dict(
            target_id=VIRTUAL_NOTE_PLAYBACK_TARGET_ID, local=local, repeat=repeat
        )
    elif action == "resume":
        command["local"] = local
    if action in ("resume", "retime"):
        command["revision"] = max(1, generation)
    if confirmed:
        command["confirmed"] = True
    return await owner.mutate_schedule(command, now, timezone, **context)
