"""Aggregate native setup availability without exposing entry configuration."""


def workspace_status(entries, loaded):
    """A single failed board never disables another loaded board's workspace."""
    if any(loaded(entry) for entry in entries):
        return "ready"
    if not entries:
        return "not_configured"
    states = [getattr(getattr(entry, "state", None), "value", None) for entry in entries]
    if any(state in ("setup_error", "migration_error", "failed_unload") for state in states):
        return "setup_error"
    return "setup_retry"
