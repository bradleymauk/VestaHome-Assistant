"""Typed one-use rotation publication; saved metadata is not this capability.

The private publication context owns target/Quiet Hours review. Only the
rotation execution owner can dispatch; originals never invoke start again.
"""

import asyncio
import hashlib
import json
from dataclasses import dataclass
from uuid import UUID

from .connected_publication import ConnectedPublication
from .domain import rotation_json
from .domain.library import LibraryError, _identity
from .domain.library_names import normalize_name
from .domain.rotation_execution import RunStatus, SlotOutcome
from .publication_author import assistant_group


@dataclass(frozen=True, slots=True, repr=False)
class RotationPublicationRequest:
    access: object
    request: dict


def parse(value):
    op = value["op"]
    fields = {"version", "op", "collection"}
    if op in {"rotation_execution", "rotation_history", "rotation_history_mixed"}:
        pass
    elif op == "rotation_deliveries":
        fields |= {"after", "epoch", "token"}
    elif op == "rotation_history_hide":
        fields |= {"operation", "snapshot", "identities", "confirmed"}
    elif op == "rotation_history_get":
        fields |= {"identity", "revision"}
        if "cursor" in value:
            fields.add("cursor")
    elif op == "rotation_publish_pending":
        fields.add("target")
    elif op == "rotation_publish_prepare":
        fields |= {"operation", "target", "name", "definition"}
        if "source_id" in value:
            fields |= {"source_id", "revision"}
        if "product" in value:
            fields.add("product")
            if value["product"] != "Note":
                raise LibraryError("invalid_publication")
    elif op == "rotation_publish_execute":
        fields |= {"operation", "permit", "confirmed"}
    elif op in {"rotation_publish_original", "rotation_publish_acknowledge"}:
        fields |= {"operation"}
        if op.endswith("acknowledge"):
            fields |= {"revision", "confirmed"}
    else:
        raise LibraryError("invalid_publication")
    if (
        op in {"rotation_history_mixed", "rotation_history_hide", "rotation_history_get"}
        and "product" in value
    ):
        fields.add("product")
        if value["product"] != "Note":
            raise LibraryError("invalid_publication")
    if op == "rotation_history_hide" and "original_only" in value:
        if value["original_only"] is not True:
            raise LibraryError("invalid_publication")
        fields.add("original_only")
    if set(value) != fields:
        raise LibraryError("invalid_publication")
    result = {
        key: _identity(value[key])
        for key in fields & {"collection", "operation", "target", "permit", "identity", "source_id"}
    }
    result["op"] = op
    for flag in ("product", "original_only"):
        if flag in fields and flag in value:
            result[flag] = value[flag]
    if op == "rotation_deliveries":
        after, epoch, token = value["after"], value["epoch"], value["token"]
        if after is None:
            if epoch is not None or token is not None:
                raise LibraryError("invalid_publication")
        elif type(after) is not int or not 0 <= after <= 2**63 - 1:
            raise LibraryError("invalid_publication")
        else:
            epoch, token = _identity(epoch), _identity(token)
        result.update(after=after, epoch=epoch, token=token)
    if "snapshot" in fields:
        snapshot, identities = value["snapshot"], value["identities"]
        if (
            type(snapshot) is not str
            or len(snapshot) != 64
            or any(c not in "0123456789abcdef" for c in snapshot)
        ):
            raise LibraryError("invalid_publication")
        if type(identities) is not list or not 1 <= len(identities) <= 30:
            raise LibraryError("invalid_publication")
        identities = [_identity(identity) for identity in identities]
        if len(set(identities)) != len(identities):
            raise LibraryError("invalid_publication")
        result.update(snapshot=snapshot, identities=identities)
    if "cursor" in fields:
        cursor = value["cursor"]
        if type(cursor) is not int or not 0 <= cursor < 120 or cursor % 16:
            raise LibraryError("invalid_publication")
        result["cursor"] = cursor
    if "confirmed" in fields:
        if type(value["confirmed"]) is not bool:
            raise LibraryError("invalid_publication")
        result["confirmed"] = value["confirmed"]
    if "revision" in fields:
        text = value["revision"]
        if (
            type(text) is not str
            or len(text) > 19
            or not text.isascii()
            or not text.isdecimal()
            or str(int(text)) != text
            or not 0 < int(text) <= 2**63 - 1
        ):
            raise LibraryError("invalid_publication")
        result["revision"] = int(text)
    if "definition" in fields:
        try:
            raw = json.dumps(value["definition"], separators=(",", ":")).encode()
            if len(raw) > 240 * 1024:
                raise ValueError()
            result["definition"] = rotation_json.from_json(
                raw.decode(), product=value.get("product", "Flagship")
            )
            if not result["definition"].can_admit:
                raise ValueError()
            result["name"] = normalize_name(value["name"])
        except ValueError, TypeError, KeyError:
            raise LibraryError("invalid_publication") from None
    return result


class RotationPublication:
    """Private permits borrow existing review/context and retain exactly one publisher."""

    def __init__(self, owner):
        self.owner = owner
        self.context = ConnectedPublication(
            owner.connected, owner.resolve, clock=lambda: owner.clock()
        )
        self.plans = {}
        self.prepare_gate = asyncio.Lock()

    def current(self, access, request, admission):
        admission()
        library = self.owner.connected.library
        if (
            self.owner.closed
            or library.connected_rotations is not self.owner
            or library._stop_task is not None
            or library.service.backup_paused
        ):
            raise LibraryError("rotation_execution_unavailable")
        if request["collection"] != library.service._startup_collection:
            raise LibraryError("connected_library_changed")
        return access

    def owned(self, access, group, collection):
        expected = (
            str(assistant_group(collection)) if access.actor.controller else access.principal.group
        )
        if access.owner(str(group)) != expected:
            raise LibraryError("connected_unauthorized")

    async def request(self, access, request, admission, fence):
        self.current(access, request, admission)
        await self.owner.call(access.check)
        op = request["op"]
        if op in {"rotation_history_mixed", "rotation_history_hide"}:
            from .rotation_mixed_history import request as mixed_history

            return await mixed_history(self.owner, access, request, admission, fence)
        if op in {"rotation_history", "rotation_history_get"}:
            from .rotation_history import read

            return await read(self.owner, access, request, admission)
        if op == "rotation_deliveries":
            from .rotation_delivery_feed import present, read

            def snapshot(records, *, create=False):
                access.check()
                if create or present(records.connection):
                    return read(records.connection, request)
                return None

            result = await self.owner.call(self.owner.transaction, snapshot)
            if result is None:
                result = await self.owner.call(
                    self.owner.transaction,
                    lambda records: snapshot(records, create=True),
                    write=True,
                )
            await self.owner.call(access.check)
            self.current(access, request, admission)
            return dict(collection=request["collection"], **result)
        if op == "rotation_execution":
            return dict(
                collection=request["collection"],
                format=1,
                publication=True,
                scheduling=self.owner.connected.library.connected_schedules is not None,
                maximum_definition_bytes=240 * 1024,
            )
        if op == "rotation_publish_prepare":
            async with self.prepare_gate:
                return await self.prepare(access, request, admission)
        if op == "rotation_publish_original":
            return await self.original(access, request, admission)
        if op == "rotation_publish_pending":
            run = await self.owner.call(self.owner.store.active, UUID(request["target"]))
            await self.finish_original_read(access, request, admission)
            if run is None or run.status != RunStatus.UNCERTAIN:
                return None
            expected = (
                str(assistant_group(request["collection"]))
                if access.actor.controller
                else access.principal.group
            )
            if access.owner(str(run.group)) != expected:
                return None
            return self._present_run_original(run, request["collection"])
        if op == "rotation_publish_acknowledge":
            return await self.acknowledge(access, request, admission, fence)
        plan = self.plans.get(request["permit"])
        if plan is None:
            return None
        row, receipt = plan["context"], plan["receipt"]
        if (
            row["actor"] != access.actor.digest
            or receipt["operation"] != request["operation"]
            or receipt["collection"] != request["collection"]
        ):
            raise LibraryError("connected_unauthorized")
        if receipt["state"] != "prepared":
            return dict(receipt)
        if self.context.timer() >= row["expires"]:
            receipt["state"] = row["receipt"]["state"] = "expired"
            return dict(receipt)
        self.context.check(row, admission)
        if (receipt["quiet_blocked"] or receipt["active_run"] is not None) and not request[
            "confirmed"
        ]:
            raise LibraryError("publication_confirmation_required")
        self.current(access, request, admission)
        await self.owner.call(access.check)
        self.context.check(row, admission)
        if receipt["state"] != "prepared":
            return dict(receipt)
        receipt["state"] = row["receipt"]["state"] = "publishing"
        task = asyncio.create_task(
            self.execute(plan, admission), name="vestahome-rotation-publication"
        )
        row["task"] = task
        await asyncio.shield(task)
        return dict(receipt)

    async def prepare(self, access, request, admission):
        definition = request["definition"]
        source = (request["source_id"], request["revision"]) if "source_id" in request else None
        fingerprint = hashlib.sha256(
            json.dumps(
                [
                    request["collection"],
                    request["target"],
                    request["name"],
                    rotation_json.to_data(definition),
                    *([source] if source is not None else []),
                ],
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        for plan in self.plans.values():
            row, receipt = plan["context"], plan["receipt"]
            if row["actor"] == access.actor.digest and receipt["operation"] == request["operation"]:
                if receipt["fingerprint"] != fingerprint:
                    raise LibraryError("invalid_publication")
                if receipt["state"] == "prepared" and self.context.timer() >= row["expires"]:
                    receipt["state"] = row["receipt"]["state"] = "expired"
                return dict(receipt)
        # A durable original, including an archived payload, is never a new start.
        original, archived = await self.owner.call(
            self.owner.store.original_evidence, UUID(request["operation"])
        )
        if original is not None or archived is not None:
            raise LibraryError("publication_original_required")
        if source is not None:
            await self.owner.call(
                self.owner.check_saved_source, access, definition, request["name"], source
            )
        await self.owner.validate_sources(access, definition)
        first = definition.entries[0]
        options = (
            {}
            if first.transition is None
            else dict(
                strategy=first.transition.strategy,
                step_interval_ms=first.transition.step_interval_ms,
                step_size=first.transition.step_size,
            )
        )
        prepared = await self.context.prepare(
            access,
            dict(
                op="publish_prepare",
                collection=request["collection"],
                operation=request["operation"],
                target=request["target"],
                message=first.message,
                options=options,
                rotation_product=definition.product,
            ),
            admission,
        )
        self.plans = {
            permit: plan for permit, plan in self.plans.items() if permit in self.context.permits
        }
        row = self.context.permits[prepared["permit"]]
        current = await self.owner.call(self.owner.store.active, UUID(request["target"]))
        if current and (
            current.status == RunStatus.UNCERTAIN
            or current.status == RunStatus.ACTIVE
            and current.last
            and current.last.outcome == SlotOutcome.CLAIMED
        ):
            self.context.permits.pop(prepared["permit"], None)
            raise LibraryError("rotation_original_required")
        active = current if current and current.status == RunStatus.ACTIVE else None
        own = active is None or access.owner(str(active.group)) == (
            str(assistant_group(request["collection"]))
            if access.actor.controller
            else access.principal.group
        )
        receipt = dict(
            prepared,
            fingerprint=fingerprint,
            rotation_name=request["name"],
            active_run=str(active.id) if active is not None and not own else None,
            first_acknowledged=False,
        )
        self.context.check(row, admission)
        self.current(access, request, admission)
        self.plans[prepared["permit"]] = dict(
            context=row,
            receipt=receipt,
            definition=definition,
            access=access,
            source=source,
            expected=active.id if active is not None else UUID(int=0),
        )
        return dict(receipt)

    async def execute(self, plan, admission):
        receipt, row = plan["receipt"], plan["context"]
        try:
            self.context.check(row, admission)
            run = await self.owner.start(
                plan["access"],
                receipt["target"],
                plan["definition"],
                receipt["rotation_name"],
                receipt["operation"],
                lambda: self.context.check(row, admission),
                expected=str(plan["expected"]),
                confirmed=receipt["active_run"] is not None,
                quiet_approved=receipt["quiet_blocked"],
                saved_source=plan["source"],
            )
            receipt["first_acknowledged"] = any(
                slot.outcome == SlotOutcome.PUBLISHED for slot in run.slots
            )
            receipt["state"] = (
                "uncertain"
                if run.status == RunStatus.UNCERTAIN
                else "running"
                if run.status == RunStatus.ACTIVE
                else "blocked"
            )
        except BaseException:
            # Original lookup settles ambiguity. This path never reissues start.
            try:
                original = await self.owner.call(
                    self.owner.store.original, UUID(receipt["operation"])
                )
            except BaseException:
                receipt["state"] = "uncertain"
            else:
                if (
                    original is not None
                    and original.last is not None
                    and original.last.outcome == SlotOutcome.PUBLISHED
                ):
                    receipt["state"] = (
                        "running" if original.status == RunStatus.ACTIVE else "blocked"
                    )
                    receipt["first_acknowledged"] = True
                else:
                    receipt["state"] = "uncertain" if original is not None else "blocked"
        finally:
            row["receipt"]["state"] = (
                receipt["state"]
                if receipt["state"] == "uncertain"
                else "published"
                if receipt["state"] == "running"
                else "blocked"
            )
            plan.pop("definition", None)
            row.pop("message", None)
            row.pop("options", None)

    async def original(self, access, request, admission):
        run, archived = await self.owner.call(
            self.owner.store.original_evidence, UUID(request["operation"])
        )
        if archived is not None:
            identity, target, group, publisher, revision, status, _digest = archived
            self.owned(access, group, request["collection"])
            result = dict(
                collection=request["collection"],
                operation=identity,
                target=target,
                publisher=publisher,
                revision=str(revision),
                state=status,
                archived=True,
                acknowledged_slots=None,
            )
        else:
            if run is None:
                for plan in self.plans.values():
                    if plan["receipt"]["operation"] != request["operation"]:
                        continue
                    creator = plan["access"]
                    group = (
                        assistant_group(request["collection"])
                        if creator.actor.controller
                        else creator.principal.group
                    )
                    self.owned(access, group, request["collection"])
                    task = plan["context"].get("task")
                    if task is not None and not task.done():
                        raise LibraryError("publication_in_progress")
                await self.finish_original_read(access, request, admission)
                return None
            self.owned(access, run.group, request["collection"])
            result = self._present_run_original(run, request["collection"])
        await self.finish_original_read(access, request, admission)
        return result

    @staticmethod
    def _present_run_original(run, collection):
        return dict(
            collection=collection,
            operation=str(run.id),
            target=str(run.target),
            publisher=run.publisher,
            revision=str(run.revision),
            state=run.status.value,
            archived=False,
            acknowledged_slots=sum(slot.outcome == SlotOutcome.PUBLISHED for slot in run.slots),
        )

    async def finish_original_read(self, access, request, admission):
        await self.owner.call(access.check)
        self.current(access, request, admission)

    async def acknowledge(self, access, request, admission, fence):
        if not request["confirmed"]:
            raise LibraryError("publication_confirmation_required")
        run = await self.owner.call(self.owner.store.original, UUID(request["operation"]))
        if run is None or run.revision != request["revision"]:
            raise LibraryError("rotation_original_changed")
        self.owned(access, run.group, request["collection"])

        def commit():
            access.check()
            fence.claim()
            access.check()

        self.current(access, request, admission)
        await self.owner.runtime.acknowledge(run, run.group, admission=commit)
        return await self.original(access, request, admission)

    def begin_close(self):
        tasks = self.context.begin_close()
        for task in tasks:
            if not task.done() and not task.cancelling():
                task.cancel()
        return tasks

    async def close(self):
        await self.context.close()
