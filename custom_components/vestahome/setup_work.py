"""Bounded startup-only worker timings; never retain outcomes or private values."""

import logging
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from time import perf_counter, thread_time

from .setup_timing import _write

_CURRENT = ContextVar("vestahome_setup_work", default=None)
_SECTIONS = frozenset(
    (
        "restore_gate",
        "library_path",
        "schema_upgrade",
        "repository_selection",
        "manifest",
        "library_snapshot",
        "sql_open",
        "merge",
        "base",
        "tags",
        "rotations",
        "catalog",
        "connected",
        "item_rows",
        "integrity",
    )
)


def validation_section(section):
    """Closed, inclusive validation costs only while a startup callable owns work."""
    job = _CURRENT.get()
    if job is None or section not in _SECTIONS:
        return nullcontext()
    return _section(job, section)


@contextmanager
def _section(job, section):
    started = job.clock()
    try:
        yield
    finally:
        elapsed = max(0.0, (job.clock() - started) * 1000)
        job.sections[section] = job.sections.get(section, 0.0) + elapsed


class SetupWork:
    """Keep queue, executor, callable and loop-return clocks on the same job."""

    def __init__(
        self, call, phase, stage, *, clock=perf_counter, cpu_clock=thread_time, report=None
    ):
        self.call, self.phase, self.stage, self.clock = call, phase, stage, clock
        self.report = report
        self.queued = clock()
        self.dispatched = self.started = self.finished = None
        self.cpu_clock = cpu_clock
        self.thread_cpu_ms = None
        self.sections = {}

    def dispatch(self):
        self.dispatched = self.clock()

    def __call__(self):
        self.started = self.clock()
        cpu_started = self.cpu_clock()
        token = _CURRENT.set(self)
        try:
            return self.call()
        finally:
            _CURRENT.reset(token)
            self.thread_cpu_ms = max(0.0, (self.cpu_clock() - cpu_started) * 1000)
            self.finished = self.clock()

    def returned(self):
        # Cancellation cannot establish that a retained SQL callable finished.
        if self.finished is None or self.dispatched is None:
            return
        now = self.clock()
        spans = (
            self.dispatched - self.queued,
            self.started - self.dispatched,
            self.finished - self.started,
            now - self.finished,
        )
        total = max(0.0, (now - self.queued) * 1000)
        if self.report is not None:
            report, self.report = self.report, None
            try:
                report(
                    self.stage,
                    tuple(max(0.0, value * 1000) for value in spans),
                    self.sections,
                    self.thread_cpu_ms,
                )
            except Exception:
                pass  # Diagnostic projection cannot replace a worker result/failure.
        _write(
            logging.WARNING if total >= 1000 else logging.DEBUG,
            "VH-SETUP-WORK phase=%s stage=%s queue_ms=%.1f executor_ms=%.1f work_ms=%.1f "
            "return_ms=%.1f total_ms=%.1f thread_cpu_ms=%.1f",
            self.phase,
            self.stage,
            *(max(0.0, value * 1000) for value in spans),
            total,
            self.thread_cpu_ms,
        )
        for section, elapsed in self.sections.items():
            _write(
                logging.WARNING if elapsed >= 1000 else logging.DEBUG,
                "VH-SETUP-VALIDATION phase=%s section=%s elapsed_ms=%.1f",
                self.phase,
                section,
                elapsed,
            )
