"""Exercise the installed Library wire and schema in owned disposable databases."""

import json
import time
import tracemalloc
from contextlib import closing
from datetime import UTC, datetime, timedelta
from functools import partial
from uuid import UUID

from custom_components.vestahome import library_receipts
from custom_components.vestahome.connected_library_authority import ServerActor
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.connected_access import COLOR_FIELD
from custom_components.vestahome.domain.library import LibraryCategory, LibraryError, LibraryItem
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.values import LOGICAL_VALUES
from custom_components.vestahome.library_catalog_schema import baseline
from custom_components.vestahome.library_installation import packaged_catalog
from tools.delete_latency_probe import GROUP, Fixture

SIZES = (1000, 2000, 2500)
PRODUCTS = ("Flagship", "Note")
MIB = 1024 * 1024
PAGE_SIZE = 64


class StorageFixture(Fixture):
    def __init__(self, count, product, *, concentrated=False):
        if product not in PRODUCTS:
            raise ValueError("Invalid synthetic product")
        self.product, self.concentrated = product, concentrated
        try:
            super().__init__(count, catalog_text=packaged_catalog(release=True))
        except BaseException:
            if hasattr(self, "temporary"):
                self.close()
            raise

    def _seed(self, count):
        # Allow the real browser path to exercise the same administrator
        # admission used for full category permutations.
        self.actor = ServerActor(None, "synthetic-storage-admin", "synthetic-storage-admin", True)
        maximum = max(LOGICAL_VALUES, key=lambda value: (len(value), value))
        message = (
            LogicalMessage([[maximum] * 22 for _ in range(6)])
            if self.product == "Flagship"
            else NoteMessage([[maximum] * 15 for _ in range(3)])
        )
        self.payload_bytes = len(message.to_json().encode())
        with closing(self.repository.database._connect(readonly=False)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            records = self.repository._records(connection, 0)
            start = connection.execute("SELECT next_order FROM collection").fetchone()[0]
            categories = [LibraryCategory(SAVED_CATEGORY_ID, "Saved")]
            if not self.concentrated:
                for index in range(31):
                    category = LibraryCategory(
                        str(UUID(int=200 + index)), f"Synthetic category {index:02}"
                    )
                    records.activate_category(category)
                    categories.append(category)
            for index, identity in enumerate(self.ids, 1):
                deleted = not self.concentrated and index % 5 == 0
                category = categories[(index - 1) % len(categories)]
                timestamp = (
                    datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=index)
                ).isoformat()
                timestamp = timestamp.replace("+00:00", "Z")
                records.write_item(
                    LibraryItem(
                        identity,
                        f"Synthetic Board {index:04}",
                        category.id,
                        message,
                        timestamp,
                        start + index,
                        revision=2 if deleted else 1,
                        trashed=deleted,
                        deleted_utc=timestamp if deleted else None,
                        device_type=self.product,
                        deleted_category_name=category.name if deleted else None,
                    )
                )
                connection.execute(
                    "INSERT INTO item_ownership VALUES(?,?,?,?,?)",
                    (identity, GROUP, "probe", index % 2, identity),
                )
            connection.execute("UPDATE collection SET next_order=?,generation=1", (start + count,))
            revision = self.roles.read()["revision"]
            for index in range(library_receipts.RECEIPT_WINDOW):
                token = library_receipts.reserve(records, bytes(32))
                connection.execute(
                    "INSERT INTO connected_operations VALUES(?,?,?,1,0,?)",
                    (token.sequence, self.actor.digest, revision, self.product),
                )
                if index % 2:
                    connection.execute(
                        "UPDATE receipts SET result='[0,[],0]' WHERE sequence=?", (token.sequence,)
                    )
            connection.execute("COMMIT")

    def request(self, op, **fields):
        if self.product == "Note" and op != "policy":
            fields["product"] = self.product
        return super().request(op, **fields)

    def intent(self, command, arguments):
        policy = self.request("policy")
        return dict(
            command=command,
            arguments=arguments,
            collection=policy["collection"],
            generation=policy["generation"],
        )

    def commit(self, intent, prepared):
        return self.request("execute", **intent, token=prepared["token"], confirmed=True)

    def copy_and_reopen(self):
        destination = self.directory / "verified.sqlite3"
        self.repository.backup(destination)
        repository = ConnectedLibraryRepository(destination, self.repository.text)
        repository.validate_startup()
        self.repository = repository
        return destination.stat().st_size


def measured(operation, *, memory=False):
    if memory:
        tracemalloc.start(1)
    started = time.perf_counter()
    try:
        result = operation()
        elapsed = time.perf_counter() - started
        peak = tracemalloc.get_traced_memory()[1] if memory else None
        return result, {"seconds": round(elapsed, 6), "python_peak_bytes": peak}
    finally:
        if memory:
            tracemalloc.stop()


def bound(metric, seconds, peak_mib=None):
    if metric["seconds"] > seconds or (
        peak_mib is not None and metric["python_peak_bytes"] > peak_mib * MIB
    ):
        raise AssertionError("Synthetic Library storage regression bound exceeded")


def page_options(fixture, deleted):
    options = dict(trashed=deleted, limit=PAGE_SIZE, include_details=True)
    if fixture.product == "Flagship":
        options["users_only"] = True
    if fixture.concentrated:
        options["category_id"] = SAVED_CATEGORY_ID
    else:
        options["recent"] = True
    return options


def walk(fixture, expected, *, deleted=False, revision=None):
    cursor, seen, tail = None, 0, None
    options = page_options(fixture, deleted)
    while True:
        page = fixture.request("items", **options, cursor=cursor)
        entries = page["entries"]
        if not 0 < len(entries) <= PAGE_SIZE:
            raise AssertionError("Library page did not advance")
        for row in entries:
            if seen >= len(expected) or row["id"] != expected[seen] or "message" in row:
                raise AssertionError("Library lost, reordered or disclosed a row")
            if revision is not None and row["revision"] != revision:
                raise AssertionError("Library category reorder lost a revision")
            seen += 1
        tail = [row["id"] for row in entries]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    if seen != len(expected):
        raise AssertionError("Library walk missed rows")
    return tail


def browse(fixture, active, deleted, report):
    for trashed, expected in ((False, active), (True, deleted)):
        key = "deleted" if trashed else "saved"
        tail, report[key + "_walk"] = measured(partial(walk, fixture, expected, deleted=trashed))
        bound(report[key + "_walk"], 60)
        options = page_options(fixture, trashed)
        first, report[key + "_first"] = measured(
            partial(fixture.request, "items", **options), memory=True
        )
        expected_head = expected[:PAGE_SIZE]
        if [row["id"] for row in first["entries"]] != expected_head:
            raise AssertionError("Library first page did not match its ordered rows")
        if first["next_cursor"] is not None:
            second, report[key + "_next"] = measured(
                partial(fixture.request, "items", **options, cursor=first["next_cursor"]),
                memory=True,
            )
            if [row["id"] for row in second["entries"]] != expected[PAGE_SIZE : 2 * PAGE_SIZE]:
                raise AssertionError("Library continuation did not match its ordered rows")
            bound(report[key + "_next"], 5, 2)
        backward, report[key + "_reverse"] = measured(
            partial(fixture.request, "items", **options, backwards=True), memory=True
        )
        if set(row["id"] for row in backward["entries"]) != set(expected[-PAGE_SIZE:]):
            raise AssertionError("Library tail window did not match forward traversal")
        if not set(tail) <= {row["id"] for row in backward["entries"]}:
            raise AssertionError("Library tail window missed the final forward page")
        for stage in (key + "_first", key + "_reverse"):
            bound(report[stage], 5, 2)


def scale(fixture):
    active = [identity for i, identity in enumerate(fixture.ids, 1) if i % 5 != 0][::-1]
    deleted = fixture.ids[4::5][::-1]
    report = dict(
        product=fixture.product,
        boards=len(fixture.ids),
        deleted=len(deleted),
        payload_bytes=fixture.payload_bytes,
        receipt_rows=library_receipts.RECEIPT_WINDOW,
        database_bytes=fixture.repository.database._path.stat().st_size,
    )
    _, report["startup"] = measured(fixture.repository.validate_startup)
    _, report["startup_traced"] = measured(fixture.repository.validate_startup, memory=True)
    bound(report["startup_traced"], 30, 16)
    user_options = {"users_only": True} if fixture.product == "Flagship" else {}
    categories, report["categories"] = measured(
        lambda: fixture.request("categories", limit=PAGE_SIZE, **user_options), memory=True
    )
    bound(report["categories"], 5, 2)
    totals = categories["counts"]
    projected = tuple(
        sum(int(row[field]) for row in categories["entries"])
        for field in ("active_count", "deleted_count")
    )
    if (int(totals["active"]), int(totals["deleted"])) != (
        len(active),
        len(deleted),
    ) or projected != (len(active), len(deleted)):
        raise AssertionError("Library rail counts did not match its rows")
    catalog, _ = baseline(fixture.repository.text)
    product_options = {"include_originals": True} if fixture.product == "Note" else {}
    originals = fixture.request(
        "items", category_id=catalog.asset(COLOR_FIELD).category_id, **product_options
    )
    if [row["id"] for row in originals["entries"]] != [COLOR_FIELD]:
        raise AssertionError("Library lost the protected Color Field")
    browse(fixture, active, deleted, report)
    verify_write_and_backup(fixture, active[0], report)
    return report


def verify_write_and_backup(fixture, identity, report):
    blank = NoteMessage.blank() if fixture.product == "Note" else LogicalMessage.blank()
    create = fixture.intent(
        "create",
        dict(name="Synthetic command", category_id=SAVED_CATEGORY_ID, message=blank.to_data()),
    )
    draft = fixture.request("prepare", **create)
    _, report["create"] = measured(lambda: fixture.commit(create, draft), memory=True)
    original = fixture.request("get", identity=identity)
    overwrite = fixture.intent(
        "overwrite", dict(identity=identity, revision=original["revision"], message=blank.to_data())
    )
    token, report["prepare"] = measured(
        lambda: fixture.request("prepare", **overwrite), memory=True
    )
    committed, report["overwrite"] = measured(lambda: fixture.commit(overwrite, token), memory=True)
    report["backup_bytes"], report["backup"] = measured(fixture.copy_and_reopen)
    recovered, report["original"] = measured(
        lambda: fixture.request("reconcile", token=token["token"]), memory=True
    )
    if recovered != committed or fixture.commit(overwrite, token) != committed:
        raise AssertionError("Library backup did not preserve the exact overwrite original")
    if fixture.request("get", identity=identity)["message"] != blank.to_data():
        raise AssertionError("Library backup did not preserve the committed typed frame")
    for stage in ("create", "prepare", "overwrite", "original"):
        bound(report[stage], 5, 2)


def ordering_scale(fixture):
    order = fixture.ids
    generation = fixture.request("policy")["generation"]
    first = fixture.request("items", category_id=SAVED_CATEGORY_ID)
    for identities, reviewed in (
        (order[:-1], generation),
        (order[:-1] + order[:1], generation),
        (order[:-1] + [str(UUID(int=777))], generation),
        (order, str(int(generation) - 1)),
    ):
        intent = fixture.intent(
            "reorder_items",
            dict(category_id=SAVED_CATEGORY_ID, identities=identities, generation=reviewed),
        )
        token = None
        try:
            token = fixture.request("prepare", **intent)
            fixture.commit(intent, token)
        except LibraryError:
            pass
        else:
            raise AssertionError("Library admitted an invalid category order")
        if token is not None and fixture.request("reconcile", token=token["token"]) is not None:
            raise AssertionError("Rejected Library order committed a receipt")
    if fixture.request("items", category_id=SAVED_CATEGORY_ID) != first:
        raise AssertionError("Rejected Library order changed its first page")
    args = dict(category_id=SAVED_CATEGORY_ID, identities=order, generation=generation)
    intent = fixture.intent("reorder_items", args)
    token, admission = measured(lambda: fixture.request("prepare", **intent), memory=True)
    result, commit = measured(lambda: fixture.commit(intent, token), memory=True)
    if int(result["generation"]) != int(generation) + 1:
        raise AssertionError("Library reorder did not advance exactly one generation")
    walk(fixture, order, revision="2")
    if fixture.commit(intent, token) != result:
        raise AssertionError("Library reorder replay changed the original")
    noop = fixture.intent("reorder_items", args | {"generation": result["generation"]})
    if (
        fixture.commit(noop, fixture.request("prepare", **noop))["generation"]
        != result["generation"]
    ):
        raise AssertionError("Library reorder no-op advanced its generation")
    fixture.repository.validate_startup()
    for metric in (admission, commit):
        bound(metric, 15, 16)
    return dict(
        product=fixture.product, ordering_boards=len(order), admission=admission, commit=commit
    )


def report(value):
    print(json.dumps(value, sort_keys=True), flush=True)
