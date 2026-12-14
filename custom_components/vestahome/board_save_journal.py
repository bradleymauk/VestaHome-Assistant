"""Retained native-save intent access over the Board Settings database."""

from .board_settings_store import BoardSettingsStore


class BoardSaveJournal:
    def __init__(self, directory):
        self._store = BoardSettingsStore(directory)
        self.directory = self._store.directory
        self.path = self._store.path

    def load(self):
        return self._store.load_intent()

    def replace(self, expected, proposed):
        return self._store.replace_intent(expected, proposed)
