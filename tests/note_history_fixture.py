"""Seed disposable typed History and Schedule fixtures without runtime migration."""

from custom_components.vestahome.note_history_store import (
    NoteHistoryStore,
    read_note_state,
)


def seed_note_preferences(repository, note_data):
    """Seed synthetic preferences and Current in their respective participants."""
    adapter = NoteHistoryStore(repository)
    adapter._settings.ensure()

    def seed(connection, state):
        adapter._write_state(connection, state, note_data)
        return repository._advance(connection, state, state.revision + 1)

    return repository._run(seed, write=True, prepare=adapter._prepare)


def bind_seeded_note_partition(adapter, note_data):
    """Seed synthetic rows, including paused occurrences, in the current format."""
    adapter._settings.ensure()

    def seed(connection, state):
        ledger = adapter._read_ledger(connection)
        if read_note_state(connection, state) is not None:
            return
        adapter._schedule_ledger.stage_attached_changes(
            connection,
            ledger,
            {"note_entries": [], "note_receipts": []},
            {
                "note_entries": note_data["schedules"],
                "note_receipts": note_data.get("schedule_receipts", []),
            },
        )
        adapter._write_state(connection, state, adapter._playground_state(note_data, ledger))
        adapter._repository._advance(connection, state, state.revision)

    adapter._repository._run(seed, write=True, prepare=adapter._prepare)
