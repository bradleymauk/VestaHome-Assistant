"""Seed disposable typed History and Schedule fixtures without runtime migration."""

from custom_components.vestahome.note_history_store import read_note_state


def note_editor(note):
    """Use real SQLite settings and the shared native Save with two synthetic devices."""
    from types import SimpleNamespace

    from custom_components.vestahome.board_management import BoardManagement, note_device
    from custom_components.vestahome.board_save_transaction import CombinedBoardSave
    from custom_components.vestahome.board_settings_host import BoardSettingsHost
    from custom_components.vestahome.board_settings_store import BoardSettingsStore
    from custom_components.vestahome.note_playground import STORAGE_KEY
    from tests.test_board_management import native_fixture

    native, entries, devices = native_fixture()
    entries.entry.data = {"playground": True}
    devices.note_device = SimpleNamespace(id="native-note", area_id=None)
    note.native_area = lambda: note_device(native.capture())[1]
    settings = BoardSettingsStore(note._store._repository._path.parent)
    owner = BoardSettingsHost(settings)
    owner.management = BoardManagement(
        owner,
        CombinedBoardSave(settings, note._store._execute, native),
        native,
        hass=SimpleNamespace(data={STORAGE_KEY: note}),
    )
    return owner


async def edit_note_profile(owner, appearance, area):
    from custom_components.vestahome.domain.board_settings import VIRTUAL_NOTE_STARTUP_ENTRY_ID

    manager = owner.management
    review = await manager.dispatch("read_workspace", None, lambda: None)
    request = {
        "entry_id": VIRTUAL_NOTE_STARTUP_ENTRY_ID,
        "revision": review["boards"]["revision"],
        "baseline": review["boards"]["baseline"],
        "target_revision": review["note"]["revision"],
        "profile": {"appearance": appearance, "area_id": area},
    }
    return await owner.run_management(
        lambda: manager.dispatch("save_target", request, lambda: None)
    )


def bind_seeded_note_partition(adapter, note_data):
    """Seed synthetic rows, including paused occurrences, in the current format."""

    def seed(connection, state):
        ledger = adapter._read_ledger(connection)
        if read_note_state(connection, state) is not None:
            return
        adapter._schedule_ledger.stage_schedule_changes(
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
