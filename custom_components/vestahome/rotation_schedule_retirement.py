"""Idempotent source retirement across the existing Library and schedule databases.

The Library commits its monotonic tombstone first. The retained worker projects
it into pending schedules before reads/claims; a crash between databases simply
repeats this projection. Claims and published run evidence are never rewritten.
"""

from dataclasses import replace

from .domain.publication_content import decode, encode
from .domain.rotations import BoardRotation
from .domain.scheduling import retain_missed


def reconcile(host):
    state = host.store.read_rotation_sources()
    if state["state"] != "ready" or "connected" not in state:
        return

    def read(records):
        if state["connected"]["collection"] != host.library.service._startup_collection:
            return {}
        changes = {}
        for row in state["entries"]:
            if row["state"] not in {"active", "missed"}:
                continue
            content = decode(row["message"])
            if type(content) is not BoardRotation:
                continue
            sources = {str(entry.board_id) for entry in content.entries}
            removed = {
                source
                for source in sources
                if records.connection.execute(
                    "SELECT 1 FROM rotation_source_retirements WHERE board=? AND generation>?",
                    (source, row.get("source_generation", 0)),
                ).fetchone()
                is not None
            }
            if removed:
                changes[row["id"]] = replace(
                    content,
                    entries=tuple(
                        entry for entry in content.entries if str(entry.board_id) not in removed
                    ),
                )
        return changes

    changes = host.library.connected_rotations.transaction(read)
    if not changes:
        return

    def apply(current):
        # Both calls run in one retained worker turn. Still fence the store image
        # so another process cannot make an old projection overwrite an edit.
        if current["store_id"] != state["store_id"] or current["generation"] != state["generation"]:
            from .domain.scheduling import ScheduleError

            raise ScheduleError("stale_schedules")
        for row in current["entries"]:
            if row["id"] not in changes:
                continue
            content = changes[row["id"]]
            row["message"] = encode(content)
            row["revision"] += 1
            if not content.has_required_occurrences:
                row.update(
                    state="missed",
                    reason="rotation_empty" if not content.has_content else "rotation_minimum",
                    claim=None,
                )
        retain_missed(current["entries"])
        current["generation"] += 1

    host.store._run(apply, write=True)
