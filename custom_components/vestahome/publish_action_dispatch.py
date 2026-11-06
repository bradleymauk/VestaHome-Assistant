"""Retained, bounded post-ACK side effects, independent of physical publication."""

import asyncio
from contextvars import ContextVar
from dataclasses import dataclass

ACTION_ORIGIN = ContextVar("vestahome_action_origin", default=False)
ROTATION_ACTION_METADATA = ContextVar("vestahome_rotation_action_metadata", default=None)


@dataclass(frozen=True, slots=True, repr=False)
class PublicationIdentity:
    board_id: str
    publisher_id: str
    publication_id: str
    rotation_id: str | None = None
    member_id: str | None = None
    occurrence: int | None = None
    physical_board_id: str | None = None

    def variables(self):
        return {
            "vestahome": {
                "board_id": self.physical_board_id or self.board_id,
                "entry_id": self.board_id,
                "publisher_id": self.publisher_id,
                "publication_id": self.publication_id,
                "rotation_id": self.rotation_id,
                "member_id": self.member_id,
                "occurrence": self.occurrence,
            }
        }


class ActionDispatcher:
    """Only actual ACK hooks admit work. No restore, receipt or retry entry point."""

    def __init__(self, invoke, outcome, *, timeout=30):
        self.invoke, self.outcome, self.timeout = invoke, outcome, timeout
        self.tasks = set()
        self.publications = set()
        self.closed = False
        self.failed = False
        self.contexts = {}
        self.context_capacity = False

    def originated(self, context=None):
        return ACTION_ORIGIN.get() or (
            context is not None
            and (context.id in self.contexts or context.parent_id in self.contexts)
        )

    def remember(self, context, root=None):
        if context is None or context.id in self.contexts:
            return
        if len(self.contexts) >= 8192:
            # Never evict a live causal marker and accidentally admit an action loop.
            self.context_capacity = True
            return
        self.contexts[context.id] = root or context.id

    def observe(self, event):
        context = event.context
        if context is not None and (
            context.id in self.contexts or context.parent_id in self.contexts
        ):
            self.remember(
                context, self.contexts.get(context.parent_id, self.contexts.get(context.id))
            )

    def acknowledged(self, identity, selected, context, *, originated=False):
        if self.closed or selected is None or originated:
            return
        if self.context_capacity or len(self.tasks) >= 32:
            self.outcome(identity, "capacity")
            return
        self.remember(context)
        if self.context_capacity:
            self.outcome(identity, "capacity")
            return
        self.outcome(identity, "pending")
        self.publications.add(identity.publication_id)
        task = asyncio.create_task(
            self._run(identity, selected, context), name="vestahome-publish-action"
        )
        self.tasks.add(task)
        task.add_done_callback(self.completed)

    def completed(self, task):
        self.tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            self.failed = True

    async def _run(self, identity, selected, context):
        token = ACTION_ORIGIN.set(True)
        status = "uncertain"
        try:
            async with asyncio.timeout(self.timeout):
                await self.invoke(identity, selected, context)
            # The start service returned; HA owns the script sequence and its trace.
            status = "completed"
        except asyncio.CancelledError:
            status = "uncertain"
        except TimeoutError:
            status = "uncertain"
        except Exception:
            status = "failed"
        finally:
            ACTION_ORIGIN.reset(token)
            # HA child tasks inherit ACTION_ORIGIN for their own lifetime. The
            # fallback ancestry index only belongs to this active service call.
            self.contexts = {key: root for key, root in self.contexts.items() if root != context.id}
            self.context_capacity = len(self.contexts) >= 8192
            self.publications.discard(identity.publication_id)
            self.outcome(identity, status)

    async def stop(self):
        self.closed = True
        tasks = tuple(self.tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            _, pending = await asyncio.wait(tasks, timeout=5)
            if pending:
                raise RuntimeError("Publish action shutdown is incomplete.")
        self.contexts.clear()
        self.publications.clear()
