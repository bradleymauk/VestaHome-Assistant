"""Strict administrator scheduling requests on the retained Library worker."""

import json
from datetime import UTC, datetime
from functools import cached_property, partial

from .domain.history import identity
from .domain.scheduling import LIMIT, ScheduleError, local_time
from .note_schedule_request import target_generation, target_operation
from .publication_author import ASSISTANT_ACTOR
from .schedule_schema import occurrence_kind
from .schedule_store import encode, pairs

MUTATIONS = ("create", "edit", "delete", "delete_selected", "quiet", "publish_now", "resume")
NATIVE_SCHEDULE_MAX_BYTES = 256 * 1024


def target_journal_for(value):
    """Only the embedded board's wire format selects a target-owned journal."""
    from .domain.assistant_playground import VIRTUAL_NOTE_SCHEDULE_STORE_ID

    return VIRTUAL_NOTE_SCHEDULE_STORE_ID if value.get("product") == "Note" else None


class NativeSchedulePayload:
    """One bounded decode for routing, direct admission and the retained worker."""

    def __init__(self, payload):
        self.value = decode_request(payload, NATIVE_SCHEDULE_MAX_BYTES)

    @property
    def target_journal(self):
        return target_journal_for(self.value)

    @property
    def installation(self):
        return self.value.get("installation") is True and self.value == {
            "op": "list",
            "installation": True,
        }

    @cached_property
    def schedule(self):
        # Other operations on this socket have their own closed request shapes.
        if self.installation:
            return {"op": "list"}
        if self.target_journal is None:
            return validate_request(self.value, native_original=True, allow_batch=True)
        command = validate_request(
            {key: value for key, value in self.value.items() if key != "product"},
            allow_batch=True,
            allow_original=True,
        )
        target_generation(command)
        if command["op"] in ("quiet", "initialize"):
            raise ScheduleError("invalid_schedule_request")
        return command

    async def execute(self, scheduler, target, timezone, admission, actor_id, worker):
        """Run one admitted native command. Only its journal supplies the transaction."""
        op = self.schedule["op"]
        admission()
        bound = self.target_journal is not None
        apply = (
            target_operation(target, self.schedule, timezone, admission, actor_id, scheduler)
            if bound
            else worker
        )
        if op == "publish_now":
            result = await scheduler.manual(
                self,
                admission=admission,
                publisher=ASSISTANT_ACTOR,
                target_commit=apply if bound else None,
            )
        else:
            result = await apply()
            if bound:
                result = encode(result)
            elif self.installation:
                admission()
                result = encode(installation_page(json.loads(result), await target.schedules()))
            elif op == "quiet":
                scheduler.invalidate()
        admission()
        return result


def installation_page(executor, target):
    """Only combine admitted metadata. Preserve independent revision and action witnesses."""
    if target is None:
        return executor
    ids = {row["id"] for row in target["entries"]}
    if any(row["id"] in ids for row in executor.get("entries", ())):
        raise ScheduleError("stale_schedules")
    return dict(installation=executor, target=target)


def native_request(payload, *, target=False):
    if type(payload) is not NativeSchedulePayload:
        payload = NativeSchedulePayload(payload)
    if target != (payload.target_journal is not None):
        raise ScheduleError("invalid_schedule_request")
    return payload.schedule


def decode_request(payload, maximum_bytes=16384):
    try:
        if (
            type(payload) is not str
            or not 1 <= len(payload) <= maximum_bytes
            or len(payload.encode()) > maximum_bytes
        ):
            raise ValueError()
        request = json.loads(payload, object_pairs_hook=pairs)
        if type(request) is not dict:
            raise ValueError()
        return request
    except ValueError, TypeError, UnicodeError, RecursionError:
        raise ScheduleError("invalid_schedule_request") from None


def parse(payload, *, maximum_bytes=16384, allow_batch=False, native_original=False):
    return validate_request(
        decode_request(payload, maximum_bytes),
        allow_batch=allow_batch,
        native_original=native_original,
    )


def validate_request(
    request,
    *,
    allow_batch=False,
    allow_original=False,
    native_original=False,
):
    try:
        if type(request) is not dict:
            raise ValueError()
        op = request.get("op")
        if op in ("list", "initialize"):
            expected = {"op"} | ({"confirm"} if op == "initialize" else set())
        elif op == "get":
            expected = {"op", "store_id", "generation", "id"}
        elif op == "original" and native_original:
            expected = {"op", "request"}
            original = request["request"]
            if (
                type(original) is not dict
                or set(original) != {"op", "request_id", "store_id", "fingerprint"}
                or original["op"] not in MUTATIONS
                or type(original["fingerprint"]) is not str
                or len(original["fingerprint"]) != 64
                or any(c not in "0123456789abcdef" for c in original["fingerprint"])
            ):
                raise ValueError()
            identity(original["store_id"])
            identity(original["request_id"])
        elif op == "original" and allow_original:
            expected = {"op", "store_id", "operation"}
            identity(request["operation"])
        elif op == "delete_selected":
            if not allow_batch:
                raise ValueError()
            expected = {"op", "store_id", "generation", "request_id", "entries", "confirm"}
            identity(request["request_id"])
            entries = request["entries"]
            if type(entries) is not list or not 2 <= len(entries) <= LIMIT * 2:
                raise ValueError()
            ids = set()
            for entry in entries:
                if (
                    type(entry) is not dict
                    or set(entry) != {"id", "revision"}
                    or type(entry["revision"]) is not int
                    or not 1 <= entry["revision"] < 2**63
                ):
                    raise ValueError()
                ids.add(identity(entry["id"]))
            if len(ids) != len(entries):
                raise ValueError()
        elif op in MUTATIONS:
            expected = {"op", "store_id", "generation", "request_id"} | (
                {"quiet"} if op == "quiet" else {"id"}
            )
            expected |= (
                {"definition"}
                if op in ("create", "edit")
                else {"revision", "override_quiet", "confirm"}
                if op == "publish_now"
                else {"confirm"}
                if op == "delete"
                else {"revision"} | ({"local"} if "local" in request else set())
                if op == "resume"
                else set()
            )
            identity(request["request_id"])
        else:
            raise ValueError()
        if set(request) != expected:
            raise ValueError()
        if "confirm" in request and request["confirm"] is not True:
            raise ValueError()
        if "store_id" in request:
            identity(request["store_id"])
        if "generation" in request:
            value = request["generation"]
            if (
                type(value) is not str
                or not value.isascii()
                or not value.isdecimal()
                or len(value) > 19
                or str(int(value)) != value
                or int(value) >= 2**63
            ):
                raise ValueError()
        if "id" in request:
            identity(request["id"])
        if op in ("publish_now", "resume") and (
            type(request["revision"]) is not int or not 1 <= request["revision"] < 2**63
        ):
            raise ValueError()
        if op == "publish_now" and type(request["override_quiet"]) is not bool:
            raise ValueError()
        if op == "resume" and "local" in request:
            local_time(request["local"])
        return request
    except ValueError, KeyError, TypeError, UnicodeError, RecursionError:
        raise ScheduleError("invalid_schedule_request") from None


def public(value):
    if value["state"] != "ready":
        return value
    return {
        "state": "ready",
        "store_id": value["store_id"],
        "generation": str(value["generation"]),
        "quiet": value["quiet"],
        "entries": [
            {
                key: entry[key]
                for key in (
                    "id",
                    "revision",
                    "series_id",
                    "target_id",
                    "local",
                    "repeat",
                    "zone",
                    "state",
                    "reason",
                )
            }
            | {"content_kind": occurrence_kind(entry)}
            for entry in value["entries"]
        ],
    }


def dispatch(
    store,
    payload,
    timezone,
    *,
    now=None,
    is_visible=None,
    before_commit=None,
    attribution=None,
    actor=None,
    computer=None,
):
    from .attribution_requests import schedule

    request = native_request(payload)
    return schedule(
        partial(_dispatch, store, request, timezone, now, is_visible, before_commit),
        attribution,
        actor,
        request,
        computer=computer,
    )


def _dispatch(store, request, timezone, now, is_visible, before_commit):
    op = request["op"]
    if op in MUTATIONS and op != "publish_now":
        # The write owns the current store, policy and generation checks.
        value = store.mutate(
            request,
            now or datetime.now(UTC),
            timezone,
            is_visible=is_visible,
            before_commit=before_commit,
        )
        return encode(public(value) | {"operation_id": request["request_id"]})
    snapshot = (
        store.read_entries_metadata()
        if op == "list"
        else store.read_snapshot(
            entry=request["id"] if op == "get" else None,
            original=request["request"]["request_id"] if op == "original" else None,
        )
    )
    if "connected" in snapshot:
        raise ScheduleError("connected_policy_required")
    if op == "initialize":
        value = store.initialize()
    elif op == "list":
        value = snapshot
    elif op == "original":
        original = request["request"]
        if snapshot.get("store_id") != original["store_id"]:
            raise ScheduleError("schedule_store_changed")
        operation = original["request_id"]
        receipt = next((row for row in snapshot["receipts"] if row["id"] == operation), None)
        if receipt and receipt["fingerprint"] != original["fingerprint"]:
            raise ScheduleError("schedule_operation_reused")
        if before_commit is not None:
            before_commit()
        return encode(
            {
                "state": "ready",
                "store_id": snapshot["store_id"],
                "generation": str(snapshot["generation"]),
                "operation_id": operation,
                "original_outcome": receipt["outcome"] if receipt else None,
            }
        )
    elif op == "get":
        value = snapshot
        if (
            value.get("store_id") != request["store_id"]
            or str(value.get("generation")) != request["generation"]
        ):
            raise ScheduleError("stale_schedules")
        entry = next((e for e in value["entries"] if e["id"] == request["id"]), None)
        if entry is None:
            raise ScheduleError("schedule_missing")
        return encode(
            {
                "state": "ready",
                "store_id": value["store_id"],
                "generation": str(value["generation"]),
                "entry": entry,
            }
        )
    else:
        raise ScheduleError("invalid_schedule_request")
    return encode(public(value))
