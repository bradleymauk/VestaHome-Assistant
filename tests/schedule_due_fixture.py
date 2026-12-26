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
