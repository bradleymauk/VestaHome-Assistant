"""Inspect execution internals in disposable tests, including unpublished slots."""

from custom_components.vestahome.rotation_run_records import read


def recent_runs(store, limit):
    def inspect(records):
        if records.rotation_schema is None:
            return ()
        return tuple(
            read(records, row[0])
            for row in records.connection.execute(
                "SELECT id FROM rotation_runs ORDER BY started_utc DESC,id LIMIT ?",
                (limit,),
            )
        )

    return store.transaction(inspect, write=False)
