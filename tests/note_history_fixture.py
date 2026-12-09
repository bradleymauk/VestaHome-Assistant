"""Prepare a disposable typed History repository for offline Note tests."""

from custom_components.vestahome.note_history_store import (
    NoteHistoryStore,
    _encode,
    _promote_note_history,
)


def prepare_offline_candidate(repository, legacy_note=None):
    payload = None if legacy_note is None else _encode(legacy_note)

    def upgrade(connection, state):
        state = _promote_note_history(connection, state)
        if payload is not None:
            NoteHistoryStore._write_state(connection, payload)
        return repository._advance(connection, state, state.revision + 1)

    return repository._run(upgrade, write=True)
