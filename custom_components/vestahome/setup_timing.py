"""Bounded setup-stage timings only; no configuration, identities or error payloads."""

import asyncio
import logging
from time import perf_counter

_LOGGER = logging.getLogger(__name__)
_SLOW_SECONDS = 10


def _write(level, message, *values):
    try:
        _LOGGER.log(level, message, *values)
    except Exception:
        pass  # Diagnostics cannot change setup, cancellation or retained recovery.


class SetupTiming:
    """One disposable observer; a single watchdog distinguishes wait from loop delay."""

    def __init__(self, phase, *, clock=perf_counter):
        self.phase, self.clock = phase, clock
        self.started = self.stage_started = clock()
        self.stage = self.slowest = "imports"
        self.slowest_ms = self.loop_lag_ms = 0.0
        self.warned = False
        self.work_count = 0
        self.work_total_ms = -1.0
        self.work_summary = "unavailable"
        self.active = True
        self.deadline = self.started + _SLOW_SECONDS
        self.timer = asyncio.get_running_loop().call_later(_SLOW_SECONDS, self._warn)

    def wrap_work(self, call, stage):
        from .setup_work import SetupWork

        # A failed/retried setup owns its own observer; no unbounded job history.
        if not self.active or self.work_count >= 16:
            return call
        self.work_count += 1
        return SetupWork(call, self.phase, stage, report=self.record_work)

    def record_work(self, stage, spans, sections, thread_cpu_ms):
        """Keep only numeric attribution for the slowest completed owned job.

        HA groups log records and retains only recent messages. Repeat this bounded
        summary in the final setup row so later imports cannot hide worker costs.
        Section clocks are inclusive; they must never be summed into elapsed work.
        """
        if not self.active:
            return
        total = sum(spans)
        if total <= self.work_total_ms:
            return
        self.work_total_ms = total
        fields = [f"stage={stage}"]
        fields.extend(
            f"{name}_ms={value:.1f}"
            for name, value in zip(("queue", "executor", "work", "return"), spans, strict=True)
        )
        fields.append(f"thread_cpu_ms={thread_cpu_ms:.1f}")
        fields.extend(
            f"{name}_ms={sections.get(name, -1.0):.1f}"
            for name in (
                "integrity",
                "merge",
                "base",
                "item_rows",
                "tags",
                "rotations",
                "catalog",
                "connected",
            )
        )
        self.work_summary = ",".join(fields)

    def _stage_elapsed(self, now):
        elapsed = max(0.0, (now - self.stage_started) * 1000)
        if elapsed > self.slowest_ms:
            self.slowest, self.slowest_ms = self.stage, elapsed
        return elapsed

    def move(self, stage):
        now = self.clock()
        elapsed = self._stage_elapsed(now)
        _write(
            logging.DEBUG,
            "VH-SETUP-STAGE phase=%s stage=%s elapsed_ms=%.1f",
            self.phase,
            self.stage,
            elapsed,
        )
        self.stage, self.stage_started = stage, now

    def _warn(self):
        now = self.clock()
        elapsed = self._stage_elapsed(now)
        self.warned = True
        self.loop_lag_ms = max(0.0, (now - self.deadline) * 1000)
        _write(
            logging.WARNING,
            "VH-SETUP-SLOW phase=%s stage=%s total_ms=%.1f stage_ms=%.1f slowest=%s slowest_ms=%.1f loop_lag_ms=%.1f",
            self.phase,
            self.stage,
            (now - self.started) * 1000,
            elapsed,
            self.slowest,
            self.slowest_ms,
            self.loop_lag_ms,
        )

    def finish(self, outcome):
        self.active = False
        self.timer.cancel()
        now = self.clock()
        self._stage_elapsed(now)
        slow = self.warned or now - self.started >= _SLOW_SECONDS
        if not self.warned:
            self.loop_lag_ms = max(0.0, (now - self.deadline) * 1000)
        _write(
            logging.WARNING if slow else logging.DEBUG,
            "VH-SETUP-TOTAL phase=%s outcome=%s total_ms=%.1f slowest=%s slowest_ms=%.1f loop_lag_ms=%.1f slow_work=%s",
            self.phase,
            outcome,
            (now - self.started) * 1000,
            self.slowest,
            self.slowest_ms,
            self.loop_lag_ms,
            self.work_summary,
        )
