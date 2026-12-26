"""In-memory synthetic failure evidence before worker error redaction."""

import json
from contextlib import contextmanager
from functools import wraps
from unittest.mock import patch

from custom_components.vestahome import computer_host
from custom_components.vestahome.board_settings_store import BoardSettingsStore


def failure_record(site, error):
    """Keep fixed sites, exception categories and numeric OS codes, never values."""
    chain, seen = [], set()
    while error is not None and id(error) not in seen and len(chain) < 8:
        seen.add(id(error))
        code, native = getattr(error, "errno", None), getattr(error, "winerror", None)
        chain.append(
            dict(
                kind="os" if isinstance(error, OSError) else "rejected",
                code=code if type(code) is int else None,
                native=native if type(native) is int else None,
            )
        )
        error = error.__cause__ or error.__context__
    return dict(site=site, chain=chain)


@contextmanager
def observe_storage_failures():
    """Observe actual stores, without changing their exceptions or persistence."""
    records = []

    def observed(site, method):
        @wraps(method)
        def call(*args, **kwargs):
            try:
                return method(*args, **kwargs)
            except Exception as error:
                records.append(failure_record(site, error))
                del records[:-16]
                raise

        return call

    with (
        patch.object(computer_host, "policy_call", observed("policy", computer_host.policy_call)),
        patch.object(
            BoardSettingsStore, "inspect", observed("settings_read", BoardSettingsStore.inspect)
        ),
        patch.object(
            BoardSettingsStore,
            "replace_intent",
            observed("journal_replace", BoardSettingsStore.replace_intent),
        ),
    ):
        try:
            yield records
        except Exception as error:
            error.add_note("Synthetic storage evidence: " + json.dumps(records[-16:]))
            raise


def storage_failure_evidence(method):
    """Attach observed worker causes only when a synthetic async case fails."""

    @wraps(method)
    async def run(*args, **kwargs):
        with observe_storage_failures():
            return await method(*args, **kwargs)

    return run
