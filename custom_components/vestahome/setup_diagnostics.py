"""Payload-free setup provenance; HA retains retry and lifecycle ownership."""

import asyncio
import logging
import time
from collections import OrderedDict
from contextvars import ContextVar
from dataclasses import dataclass
from functools import wraps
from uuid import uuid4

from .errors import CannotConnect, InvalidAuth
from .library_database import LibraryStorageError
from .setup_timing import SetupTiming

_LOGGER = logging.getLogger(__name__)
_STAGES = frozenset(
    (
        "imports",
        "configuration",
        "attribution",
        "platform_preparation",
        "commands",
        "library",
        "library_start",
        "library_history",
        "library_attach",
        "library_removals",
        "computers",
        "board_settings",
        "gateway",
        "shared_settings",
        "device",
        "playground_first_read",
        "board_first_read",
        "board_initial_settings",
        "platforms",
    )
)
_CURRENT = ContextVar("vestahome_setup_stage", default=None)
_RECENT = OrderedDict()


@dataclass(slots=True)
class _Attempt:
    phase: str
    stage: str = "imports"
    timing: object = None


def setup_stage(stage):
    """Only source-owned stage identifiers, never configuration or user labels."""
    if stage not in _STAGES:
        raise ValueError("Invalid setup diagnostic stage.")
    if (attempt := _CURRENT.get()) is not None:
        attempt.stage = stage
        if attempt.timing is not None:
            attempt.timing.move(stage)


def setup_work(call):
    """Capture the submitting setup owner, never a later scheduler pump's context."""
    attempt = _CURRENT.get()
    if attempt is None or attempt.timing is None:
        return call
    return attempt.timing.wrap_work(call, attempt.stage)


def library_setup_stage(stage):
    """Refine integration startup without changing entry retry classifications."""
    attempt = _CURRENT.get()
    if attempt is not None and attempt.phase == "integration":
        setup_stage(stage)


def _direct_reason(error):
    if type(error) is LibraryStorageError:
        return (
            {
                "library_busy": "library_busy",
                "library_not_ready": "library_not_ready",
                "library_closed": "library_closed",
                "library_unavailable": "library_unavailable",
                "invalid_library_store": "invalid_library_store",
            }.get(error.code, "library_storage")
            if type(error.code) is str
            else "library_storage"
        )
    if isinstance(error, InvalidAuth):
        return "authentication"
    if isinstance(error, CannotConnect):
        return "connection"
    if isinstance(error, TimeoutError):
        return "timeout"
    return "unexpected"


def _reason(error):
    # HA may wrap the first refresh failure. Inspect only a short explicit
    # cause chain and classify known types/codes without formatting any error.
    for _ in range(4):
        reason = _direct_reason(error)
        if reason != "unexpected" or error.__cause__ is None:
            return reason
        error = error.__cause__
    return "unexpected"


def _family(error):
    kind = type(error)
    if (kind.__module__, kind.__name__) in {
        ("homeassistant.exceptions", "ConfigEntryNotReady"),
        ("homeassistant.helpers.update_coordinator", "UpdateFailed"),
    }:
        return kind.__name__
    for kind in (
        LibraryStorageError,
        TimeoutError,
        ConnectionError,
        PermissionError,
        ImportError,
        AttributeError,
        TypeError,
        ValueError,
        RuntimeError,
    ):
        if isinstance(error, kind):
            return kind.__name__
    return "Exception"


def _report(attempt, reason, family):
    """Bound repeated setup failures without retaining exceptions or entry IDs."""
    now = time.monotonic()
    key = (attempt.phase, attempt.stage, reason, family)
    reference, last, count = _RECENT.pop(key, (uuid4().hex, float("-inf"), 0))
    count = min(count + 1, 2**31 - 1)
    emit = now - last >= 60
    _RECENT[key] = (reference, now if emit else last, count)
    if len(_RECENT) > 32:
        _RECENT.popitem(last=False)
    if emit:
        try:
            _LOGGER.warning(
                "VH-SETUP-FAILED phase=%s stage=%s reason=%s family=%s reference=%s count=%d",
                attempt.phase,
                attempt.stage,
                reason,
                family,
                reference,
                count,
            )
        except Exception:
            pass  # A broken logging handler cannot replace the setup failure or recurse.
    return reference


def diagnose_setup(phase):
    """Add provenance without retrying work or changing publication ownership."""
    if phase not in ("integration", "entry"):
        raise ValueError("Invalid setup diagnostic phase.")

    def decorate(action):
        @wraps(action)
        async def run(*args, **kwargs):
            timing = SetupTiming(phase)
            attempt = _Attempt(phase, timing=timing)
            token = _CURRENT.set(attempt)
            outcome = "failed"
            try:
                result = await action(*args, **kwargs)
                outcome = "returned"
                return result
            except asyncio.CancelledError:
                outcome = "cancelled"
                raise
            except Exception as error:
                reason = _reason(error)
                reference = _report(attempt, reason, _family(error))
                # library_busy is thrown by the local gate before dispatch. HA
                # retries the existing idempotent entry setup, never a sent command.
                if (
                    phase == "entry"
                    and attempt.stage == "attribution"
                    and _direct_reason(error) == "library_busy"
                ):
                    from homeassistant.exceptions import ConfigEntryNotReady

                    raise ConfigEntryNotReady(
                        f"VestaHome is waiting for Library startup work. Reference: {reference}"
                    ) from None
                raise
            finally:
                _CURRENT.reset(token)
                timing.finish(outcome)

        return run

    return decorate


def report_setup_issue(error):
    """Report a degraded setup participant without upgrading its authority."""
    if (attempt := _CURRENT.get()) is not None:
        _report(attempt, _reason(error), _family(error))
