"""Real attribution budget for disposable publication and replay tests."""

import sqlite3
from contextlib import closing

from custom_components.vestahome.attribution_store import LIMIT


def leave_one_attribution_slot(store, *, scope="synthetic-library"):
    """Fill an initialized fixture without changing the production admission limit."""
    with closing(sqlite3.connect(store.path.as_uri() + "?mode=rw", uri=True)) as connection:
        count = connection.execute("SELECT count(*) FROM actions").fetchone()[0]
        connection.executemany(
            "INSERT INTO actions VALUES(?,?,?,?)",
            (
                (scope, "create", f"subject-{index}", "synthetic-actor")
                for index in range(LIMIT - count - 1)
            ),
        )
        connection.commit()
