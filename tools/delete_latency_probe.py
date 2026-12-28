"""Offline delete profiling in internally owned disposable stores; no path input."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from collections import defaultdict
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome import (  # noqa: E402
    connected_library_delta,
    connected_library_repository,
    library_receipts,
    rotation_records,
)
from custom_components.vestahome.attribution_store import AttributionStore  # noqa: E402
from custom_components.vestahome.connected_library_authority import (  # noqa: E402
    ConnectedAuthority,
    ServerActor,
)
from custom_components.vestahome.connected_library_records import ConnectedRecords  # noqa: E402
from custom_components.vestahome.connected_library_repository import (  # noqa: E402
    ConnectedLibraryRepository,
)
from custom_components.vestahome.connected_library_wire import dispatch  # noqa: E402
from custom_components.vestahome.connected_role_store import ConnectedRoleStore  # noqa: E402
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID  # noqa: E402
from custom_components.vestahome.domain.library import LibraryItem  # noqa: E402
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage  # noqa: E402
from custom_components.vestahome.domain.rotations import (  # noqa: E402
    BoardRotation,
    RotationEntry,
    RotationTiming,
)
from custom_components.vestahome.domain.saved_rotation import SavedRotation  # noqa: E402
from tools.validate import deny_network  # noqa: E402

STAMP = "2026-01-01T00:00:00Z"
GROUP = str(UUID(int=900))


def check_probe_toolchain():
    """Keep gate diagnostics on stderr and stdout a machine-readable report."""
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-W",
            "error",
            "-c",
            "from tools.validate import check_toolchain; check_toolchain()",
        ],
        cwd=ROOT,
        stdout=sys.stderr,
        check=True,
        timeout=60,
    )


class Fixture:
    """Only this owner allocates paths. Bulk fixture setup is not an ingestion benchmark."""

    def __init__(self, count, *, catalog_text=None, product="Flagship"):
        if product not in ("Flagship", "Note"):
            raise ValueError("Unsupported probe product.")
        self.product = product
        if type(count) is not int or not 32 <= count <= 2500:
            raise ValueError("Synthetic size must be 32–2500.")
        self.temporary = tempfile.TemporaryDirectory(prefix="vestahome-delete-probe-")
        self.directory = Path(self.temporary.name)
        self.repository = ConnectedLibraryRepository(
            self.directory / "library.sqlite3",
            (ROOT / "contracts/spec/graphic-catalog-v1.json").read_text("utf-8")
            if catalog_text is None
            else catalog_text,
        )
        self.repository.create_fresh()
        self.roles = ConnectedRoleStore(self.directory / "roles.sqlite3")

        def seed_roles(value):
            value["groups"][GROUP] = "User"
            value["computers"]["probe"] = dict(
                user="synthetic", token="synthetic", group=GROUP, approved=True
            )

        self.roles.change(0, seed_roles, lambda: None)
        self.authority = ConnectedAuthority(self.roles)
        self.actor = ServerActor("probe", "synthetic", "synthetic")
        self.attribution = AttributionStore(self.directory / "actors.sqlite3")
        self.attribution.initialize()
        self.ids = [str(UUID(int=10000 + index)) for index in range(count)]
        self._seed(count)
        self.repository.validate_startup()
        self.collection = self.request("policy")["collection"]

    def _seed(self, count):
        message = NoteMessage.blank() if self.product == "Note" else LogicalMessage.blank()
        with closing(self.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            records = ConnectedRecords(connection, 0, products=self.product == "Note")
            records.product_scope = self.product
            initial = connection.execute("SELECT next_order FROM collection").fetchone()[0]
            for index, identity in enumerate(self.ids):
                records.write_item(
                    LibraryItem(
                        identity,
                        f"Probe {index:04}",
                        SAVED_CATEGORY_ID,
                        message,
                        STAMP,
                        initial + index + 1,
                        device_type=self.product,
                    )
                )
                connection.execute(
                    "INSERT INTO item_ownership VALUES(?,?,?,?,?)",
                    (identity, GROUP, "probe", index % 2, identity),
                )
            definition = BoardRotation(
                tuple(
                    RotationEntry(UUID(int=30000 + i), UUID(identity), message)
                    for i, identity in enumerate((self.ids[-4], self.ids[-2]))
                ),
                RotationTiming(2, 10),
            )
            for index in range(count // 2):
                identity = str(UUID(int=100000 + index))
                rotation_records.write(
                    records,
                    SavedRotation(
                        identity,
                        f"Rotation {index:04}",
                        definition,
                        owner_group=GROUP,
                        private=bool(index % 2),
                        revision=1,
                        created_utc=STAMP,
                    ),
                    creator="probe",
                    lineage=identity,
                )
            connection.execute("UPDATE collection SET next_order=?", (initial + count,))
            # A full retained window exercises expiry/CASCADE work. These are
            # synthetic pending reservations, not a benchmark of public ingestion.
            digest = connected_library_repository.fingerprint(
                self.actor, "delete", dict(identity=self.ids[-1], revision=1)
            )
            revision = self.roles.read()["revision"]
            for _ in range(library_receipts.RECEIPT_WINDOW):
                token = library_receipts.reserve(records, digest)
                connection.execute(
                    "INSERT INTO connected_operations"
                    "(sequence,actor,policy_revision,generation,warning,product) VALUES(?,?,?,0,0,?)",
                    (token.sequence, self.actor.digest, revision, self.product),
                )
            connection.execute("COMMIT")

    @staticmethod
    def rewrite_rotations(connection, transform):
        """Reseed disposable rows through the production definition and index writer."""
        records = ConnectedRecords(connection, 0)
        rows = connection.execute(
            "SELECT id,product,creator,lineage FROM rotations ORDER BY id"
        ).fetchall()
        for index, (identity, product, creator, lineage) in enumerate(rows):
            current = rotation_records.read(records, identity, product=product)
            rotation_records.write(
                records, transform(index, current), creator=creator, lineage=lineage
            )

    def close(self):
        self.temporary.cleanup()

    def request(self, op, **fields):
        class Fence:
            def claim(self):
                pass

        return json.loads(
            dispatch(
                self.repository,
                self.authority,
                self.actor,
                json.dumps(dict(version=2, op=op, **fields)),
                Fence(),
                self.attribution,
            )
        )["result"]

    def prepare(self, identity, command="delete"):
        policy = self.request("policy")
        item = self.request("get", identity=identity)
        request = dict(
            command=command,
            arguments=dict(identity=identity, revision=item["revision"]),
            generation=policy["generation"],
            collection=policy["collection"],
        )
        return self.request("prepare", **request), request

    def execute(self, prepared, request):
        return self.request("execute", **request, token=prepared["token"], confirmed=False, delta=1)


class Profile:
    """Exclusive elapsed stages; no SQL text, paths, names, arguments or results retained."""

    def __init__(self):
        self.totals = defaultdict(float)
        self.calls = defaultdict(int)
        self.stack = []
        self.phase = "verification"

    @contextmanager
    def stage(self, label):
        previous = self.phase
        if label in {"prepare.other", "execute.other"}:
            self.phase, label = label.split(".")
        label = self.phase + "." + label
        started = perf_counter()
        frame = [0.0]
        self.stack.append(frame)
        try:
            yield
        finally:
            elapsed = perf_counter() - started
            self.stack.pop()
            self.totals[label] += elapsed - frame[0]
            self.calls[label] += 1
            if self.stack:
                self.stack[-1][0] += elapsed
            self.phase = previous

    def wrap(self, label, call):
        def measured(*args, **kwargs):
            with self.stage(label):
                return call(*args, **kwargs)

        return measured

    def statement_label(self, sql):
        """Closed SQL categories only; never retain statement text or values."""
        verb = sql.split(maxsplit=1)[0].upper()
        return {"COMMIT": "sql.commit", "BEGIN": "sql.begin", "ATTACH": "sql.attach"}.get(
            verb, "sql.statement"
        )

    @contextmanager
    def instrument(self, fixture):
        profile = self
        role_uri = fixture.roles.path.as_uri()

        class Cursor(sqlite3.Cursor):
            def __next__(self):
                with profile.stage("sql.fetch"):
                    return super().__next__()

            def fetchone(self):
                with profile.stage("sql.fetch"):
                    return super().fetchone()

            def fetchall(self):
                with profile.stage("sql.fetch"):
                    return super().fetchall()

        class Connection(sqlite3.Connection):
            def execute(self, sql, parameters=()):
                label = profile.statement_label(sql)
                if self.is_role_store:
                    label = "role." + label
                with profile.stage(label):
                    return self.cursor(factory=Cursor).execute(sql, parameters)

        original = sqlite3.connect

        def connect(database, *args, **kwargs):
            connection = original(database, *args, **kwargs, factory=Connection)
            connection.is_role_store = str(database).partition("?")[0] == role_uri
            return connection

        with ExitStack() as stack:
            stack.enter_context(
                patch.object(os, "fsync", side_effect=self.wrap("file.fsync", os.fsync))
            )
            stack.enter_context(
                patch.object(
                    fixture.attribution,
                    "attach",
                    side_effect=self.wrap("attribution.attach", fixture.attribution.attach),
                )
            )
            stack.enter_context(
                patch.object(
                    fixture.attribution,
                    "write",
                    side_effect=self.wrap("attribution.write", fixture.attribution.write),
                )
            )
            stack.enter_context(
                patch.object(sqlite3, "connect", side_effect=self.wrap("sql.open", connect))
            )
            stack.enter_context(
                patch.object(
                    fixture.roles,
                    "read_authority",
                    side_effect=self.wrap("role.read", fixture.roles.read_authority),
                )
            )
            for module, name, label in (
                (library_receipts, "reserve", "receipt.reserve"),
                (fixture.repository, "_find_original", "receipt.lookup"),
                (connected_library_repository, "fingerprint", "receipt.fingerprint"),
                (connected_library_delta, "project_board_row", "delta.project"),
            ):
                stack.enter_context(
                    patch.object(module, name, side_effect=self.wrap(label, getattr(module, name)))
                )
            yield

    def report(self):
        return {
            label: dict(calls=self.calls[label], exclusive_ms=round(value * 1000, 3))
            for label, value in sorted(self.totals.items())
        }


def profile_size(count, samples):
    fixture = Fixture(count)
    try:
        results = {"prepare": [], "execute": []}
        profiles = {}
        for instrumented in (False, True):
            profile = Profile()
            with profile.instrument(fixture) if instrumented else ExitStack():
                for index in range(samples):
                    identity = fixture.ids[index + int(instrumented) * samples]
                    policy = fixture.request("policy")
                    request = dict(
                        command="delete",
                        arguments=dict(identity=identity, revision="1"),
                        generation=policy["generation"],
                        collection=policy["collection"],
                    )
                    with profile.stage("prepare.other"):
                        start = perf_counter()
                        prepared = fixture.request("prepare", **request)
                        if not instrumented:
                            results["prepare"].append((perf_counter() - start) * 1000)
                    with profile.stage("execute.other"):
                        start = perf_counter()
                        result = fixture.execute(prepared, request)
                        if not instrumented:
                            results["execute"].append((perf_counter() - start) * 1000)
                    if (
                        result["references"] != [[identity, "2"]]
                        or int(result["generation"]) != int(request["generation"]) + 1
                        or not result.get("delta")
                    ):
                        raise AssertionError("Delete receipt/delta was not verified.")
                    original = fixture.request("reconcile", token=prepared["token"])
                    if {key: result[key] for key in original} != original:
                        raise AssertionError("Original receipt changed.")
            if instrumented:
                profiles = profile.report()
        fixture.repository.validate_startup()
        return dict(
            boards=count,
            rotations=count // 2,
            retained_receipts=library_receipts.RECEIPT_WINDOW,
            samples=samples,
            uninstrumented_ms={
                key: dict(mean=round(sum(values) / len(values), 3), median=round(median(values), 3))
                for key, values in results.items()
            },
            profiled=profiles,
        )
    finally:
        fixture.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[100, 1000, 2500])
    parser.add_argument("--samples", type=int, default=5)
    options = parser.parse_args()
    if not 1 <= options.samples <= 10:
        parser.error("Samples must be 1–10.")
    check_probe_toolchain()
    sys.addaudithook(deny_network)
    print(
        json.dumps(
            dict(
                kind="offline-delete-profile",
                sqlite=sqlite3.sqlite_version,
                commit_boundary="Includes SQLite synchronization; not a pure fsync measurement.",
                cases=[profile_size(size, options.samples) for size in options.sizes],
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
