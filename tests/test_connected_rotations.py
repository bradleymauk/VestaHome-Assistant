"""Real saved-rotation SQL/wire admission, private sources and retained originals."""

import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from custom_components.vestahome import rotation_records
from custom_components.vestahome.attribution_retention import _library_retention_keys
from custom_components.vestahome.attribution_store import AttributionStore
from custom_components.vestahome.connected_library_records import ConnectedRecords
from custom_components.vestahome.connected_library_repository import ConnectedLibraryRepository
from custom_components.vestahome.connected_library_wire import dispatch
from custom_components.vestahome.diagnostic_storage import snapshot
from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain.library import LibraryError
from custom_components.vestahome.domain.message import LogicalMessage, NoteMessage
from custom_components.vestahome.domain.rotation_sources import BLANK_SOURCE_ID
from custom_components.vestahome.domain.rotations import (
    BoardRotation,
    RotationEntry,
    RotationTiming,
    RotationTransition,
)
from custom_components.vestahome.domain.saved_rotation import ROOT_ID
from custom_components.vestahome.library_metadata_pages import bounded_page
from tests.test_connected_library import ConnectedLibraryFixture, Fence


class ConnectedRotationTests(ConnectedLibraryFixture, unittest.TestCase):
    def test_save_checks_sources_and_previous_definition_once_per_transaction(self):
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            scope = {"product": "Note"} if product == "Note" else {}
            for actor in ("controller", "alice"):
                name = f"{product} {actor}"
                board = self.create_product_board("alice", name, product)
                identity = str(uuid4())
                for revision in ("0", "1"):
                    with self.subTest(product=product, actor=actor, revision=revision):
                        definition = BoardRotation(
                            tuple(
                                RotationEntry(uuid4(), UUID(board["id"]), frame) for _ in range(2)
                            ),
                            product=product,
                        )
                        request = dict(
                            **scope,
                            command="rotation_save",
                            generation=self.generation(),
                            arguments=dict(
                                identity=identity,
                                revision=revision,
                                category_id=ROOT_ID,
                                name=name,
                                definition=rotation_json.to_data(definition),
                            ),
                        )
                        with (
                            patch.object(
                                ConnectedRecords,
                                "active_rotation_sources",
                                autospec=True,
                                side_effect=ConnectedRecords.active_rotation_sources,
                            ) as sources,
                            patch.object(
                                rotation_records, "read", wraps=rotation_records.read
                            ) as read,
                        ):
                            prepared = self.request(actor, "prepare", **request)
                            self.assertEqual(
                                (sources.call_count, read.call_count), (1, int(revision))
                            )
                            token = prepared["token"]
                            receipt = self.request(
                                actor,
                                "execute",
                                **request,
                                token=token,
                                confirmed=prepared["confirmation_required"],
                                delta=1,
                            )
                            self.assertEqual(
                                (sources.call_count, read.call_count), (2, 2 * int(revision))
                            )
                            self.assertEqual(
                                len(receipt.pop("delta")["rotations"]), int(revision) + 1
                            )
                            self.repository = ConnectedLibraryRepository(
                                self.repository.database._path, self.text
                            )
                            self.repository.validate_startup()
                            original = self.request(actor, "reconcile", token=token, **scope)
                            self.assertEqual(original, receipt)
                            self.assertEqual(sources.call_count, 2)
                        stored = self.query(actor, "rotation_get", identity=identity, **scope)
                        self.assertEqual(stored["definition"], request["arguments"]["definition"])

    def test_private_copy_with_public_members_retains_tags_and_privacy_after_restart(self):
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            with self.subTest(product=product):
                scope = {"product": product} if product == "Note" else {}

                def save(arguments, scope=scope):
                    request = dict(
                        **scope,
                        command="rotation_save",
                        arguments=arguments,
                        generation=self.generation(),
                    )
                    token = self.request("alice", "prepare", **request)["token"]
                    receipt = self.request(
                        "alice", "execute", **request, token=token, confirmed=False
                    )
                    return token, receipt

                boards = [
                    self.create_product_board("alice", product + n, product) for n in ("One", "Two")
                ]
                definition = rotation_json.to_data(
                    BoardRotation(
                        tuple(RotationEntry(uuid4(), UUID(x["id"]), frame) for x in boards),
                        product=product,
                    )
                )
                source, copy = str(uuid4()), str(uuid4())
                tags = ["Straße", "Office", "Café", "東京", "Été"]
                save(
                    dict(
                        identity=source,
                        revision="0",
                        name="Private",
                        category_id=ROOT_ID,
                        definition=definition,
                        private=True,
                        tags=tags,
                    )
                )
                original = self.query("alice", "rotation_get", identity=source, **scope)
                token, receipt = save(
                    dict(
                        identity=copy,
                        revision="0",
                        name="Separate name",
                        category_id=ROOT_ID,
                        definition=original["definition"],
                        private=original["private"],
                        tags=original["tags"],
                    )
                )
                self.repository = ConnectedLibraryRepository(
                    self.repository.database._path, self.text
                )
                self.repository.validate_startup()
                self.assertEqual(self.request("alice", "reconcile", token=token, **scope), receipt)
                for identity in (source, copy):
                    stored = self.query("alice", "rotation_get", identity=identity, **scope)
                    self.assertCountEqual(stored["tags"], tags)
                    self.assertTrue(stored["private"])
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        self.query("bob", "rotation_get", identity=identity, **scope)

    def test_observed_recent_category_cursor_keeps_the_explicit_product(self):
        category = str(uuid4())
        self.execute(
            "alice",
            "rotation_add_category",
            dict(identity=category, parent=ROOT_ID, name="Second category"),
        )
        policy = self.request("alice", "policy")

        def small_rail(rows, project, limit, **kwargs):
            return bounded_page(rows, project, 1, **kwargs)

        for product in ("Note", "Flagship"):
            with patch("custom_components.vestahome.rotation_queries.bounded_page", small_rail):
                first = self.query(
                    "alice",
                    "rotation_items",
                    product=product,
                    limit=256,
                    cursor=None,
                    sort="recent",
                    tags=[],
                    match_all=False,
                    trashed=False,
                    observation_policy_revision=policy["policy_revision"],
                )["categories"]
            cursor = first["next"]
            self.assertIsNotNone(cursor)
            second = self.query(
                "alice", "rotation_categories", product=product, limit=100, cursor=cursor
            )
            self.assertEqual(
                [row["id"] for row in first["entries"] + second["entries"]],
                sorted([ROOT_ID, category]),
            )
            with self.assertRaisesRegex(LibraryError, "stale_rotation_cursor"):
                self.query("alice", "rotation_categories", limit=100, cursor=cursor)

    def test_browser_rotation_windows_and_originals_on_fresh_mixed_product_store(self):
        writes = []
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            definition = rotation_json.to_data(
                BoardRotation(
                    tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2)),
                    product=product,
                )
            )
            for index in range(2):
                identity = str(uuid4())
                arguments = dict(
                    identity=identity,
                    revision="0",
                    category_id=ROOT_ID,
                    name="Shared title" if index else f"{product} saved Rotation 0",
                    definition=definition,
                    tags=["FixtureTag", "Straße"] if not index else [],
                )
                scope = {"product": product} if product == "Note" else {}
                request = dict(
                    **scope,
                    command="rotation_save",
                    arguments=arguments,
                    generation=self.generation(),
                )
                token = self.request("controller", "prepare", **request)["token"]
                receipt = self.request(
                    "controller", "execute", token=token, confirmed=False, **request
                )
                writes.append((product, identity, token, receipt))

        with patch(
            "custom_components.vestahome.rotation_records.read",
            side_effect=AssertionError("Rotation page must skip definition decoding"),
        ):
            for product in ("Flagship", "Note"):
                policy = self.request("controller", "policy")
                review = dict(
                    product=product,
                    category_id=ROOT_ID,
                    generation=self.generation(),
                    policy_revision=policy["policy_revision"],
                )
                exact = self.query("controller", "rotation_category_review", **review)
                self.assertEqual(exact["rotations"], 4)
                self.assertEqual(exact["folders"], 0)
                self.assertEqual(exact["category"]["id"], ROOT_ID)
                source = next(identity for kind, identity, _, _ in writes if kind == product)
                target = self.query(
                    "controller", "rotation_category_review", **review, source=source
                )
                self.assertEqual(target["source"]["id"], source)
                self.assertNotIn("definition", target["source"])
                counts = self.query(
                    "controller", "rotation_category_counts", product=product, limit=1, cursor=None
                )
                self.assertEqual(counts["entries"][0]["active_count"], 2)
                with self.assertRaisesRegex(LibraryError, "stale_generation"):
                    self.query(
                        "controller", "rotation_category_review", **(review | {"generation": "0"})
                    )
                page = dict(
                    product=product,
                    limit=1,
                    cursor=None,
                    trashed=False,
                    tags=[],
                    match_all=False,
                    category_id=ROOT_ID,
                )
                first = self.query("controller", "rotation_items", **page)
                self.assertIsNotNone(first["next"])
                second = self.query(
                    "controller", "rotation_items", **(page | {"cursor": first["next"]})
                )
                self.assertCountEqual(
                    [row["id"] for row in first["entries"] + second["entries"]],
                    [identity for kind, identity, _, _ in writes if kind == product],
                )
                self.assertIsNone(second["next"])
                other_product = "Note" if product == "Flagship" else "Flagship"
                with self.assertRaisesRegex(LibraryError, "stale_rotation_cursor"):
                    self.query(
                        "controller",
                        "rotation_items",
                        **(page | {"product": other_product, "cursor": first["next"]}),
                    )
                recent_page = page | {"sort": "recent"}
                observed_recent = self.query(
                    "controller",
                    "rotation_items",
                    **(recent_page | {"observation_policy_revision": policy["policy_revision"]}),
                )
                self.assertEqual(observed_recent["categories"]["entries"][0]["active_count"], 2)
                recent = self.query("controller", "rotation_items", **recent_page)
                self.assertIsNotNone(recent["next"])
                continuation = self.query(
                    "controller", "rotation_items", **(recent_page | {"cursor": recent["next"]})
                )
                self.assertCountEqual(
                    [row["id"] for row in recent["entries"] + continuation["entries"]],
                    [identity for kind, identity, _, _ in writes if kind == product],
                )
                with self.assertRaisesRegex(LibraryError, "stale_rotation_cursor"):
                    self.query(
                        "controller", "rotation_items", **(page | {"cursor": recent["next"]})
                    )
                tagged = self.query(
                    "controller", "rotation_items", **(page | {"tags": ["strasse"]})
                )
                self.assertEqual(
                    [(row["id"], row["tags"]) for row in tagged["entries"]],
                    [
                        (
                            next(identity for kind, identity, _, _ in writes if kind == product),
                            ["FixtureTag", "Straße"],
                        )
                    ],
                )
                self.assertEqual(
                    self.query("controller", "rotation_items", **(page | {"trashed": True}))[
                        "entries"
                    ],
                    [],
                )

        deleted = {}
        for product in ("Flagship", "Note"):
            identity = next(identity for kind, identity, _, _ in writes if kind == product)
            scope = {"product": product} if product == "Note" else {}
            policy = self.request("controller", "policy")
            lookup = dict(
                name=f" {product.lower()} saved rotation 0 ",
                editing=None,
                revision=None,
                generation=policy["generation"],
                policy_revision=policy["policy_revision"],
            )
            match = self.query("controller", "rotation_find_name", **scope, **lookup)
            self.assertFalse(match["blocked"])
            self.assertEqual(match["entry"]["id"], identity)
            self.assertNotIn("definition", match["entry"])
            other = "Note" if product == "Flagship" else "Flagship"
            opposite = self.query("controller", "rotation_find_name", product=other, **lookup)
            self.assertFalse(opposite["blocked"])
            self.assertIsNone(opposite["entry"])
            preview = self.query(
                "controller",
                "rotation_get",
                **scope,
                identity=identity,
                preview_revision=match["entry"]["revision"],
                policy_revision=policy["policy_revision"],
            )
            self.assertEqual(preview["entry"]["id"], identity)
            self.assertEqual(preview["entry"]["definition"].get("product", "Flagship"), product)
            request = dict(
                **scope,
                command="rotation_delete",
                generation=self.generation(),
                arguments={"identity": identity, "revision": "1"},
            )
            token = self.request("controller", "prepare", **request)["token"]
            receipt = self.request("controller", "execute", token=token, confirmed=True, **request)
            deleted[product] = (identity, token, receipt)
            with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
                self.query("controller", "rotation_find_name", **scope, **lookup)

        backup = self.directory / "mixed-rotation-backup.sqlite3"
        self.repository.backup(backup)
        self.repository = ConnectedLibraryRepository(backup, self.text)
        self.repository.validate_startup()
        for product, identity, token, receipt in writes:
            scope = {"product": product} if product == "Note" else {}
            self.assertEqual(self.request("controller", "reconcile", token=token, **scope), receipt)
            other = "Note" if product == "Flagship" else "Flagship"
            for op in ("rotation_get", "rotation_metadata"):
                with self.assertRaisesRegex(LibraryError, "unknown_rotation"):
                    self.query("controller", op, identity=identity, product=other)
            row = self.query("controller", "rotation_get", identity=identity, product=product)
            self.assertEqual(row["revision"], "2" if identity == deleted[product][0] else "1")
            self.assertEqual(
                row["tags"], ["FixtureTag", "Straße"] if row["revision"] == "2" else []
            )
        for product, (identity, token, receipt) in deleted.items():
            scope = {"product": product} if product == "Note" else {}
            self.assertEqual(self.request("controller", "reconcile", token=token, **scope), receipt)
            window = self.query(
                "controller",
                "rotation_items",
                **scope,
                limit=10,
                cursor=None,
                trashed=True,
                tags=[],
                match_all=False,
            )
            self.assertEqual([row["id"] for row in window["entries"]], [identity])
        with closing(self.repository.database._connect(readonly=True)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT count(*) FROM rotation_definitions WHERE json_type(payload,'$.tags') IS NOT NULL"
                ).fetchone(),
                (0,),
            )
            for prefix, index in (
                ("", "rotation_product_members"),
                ("category_id=? AND ", "rotation_category_members"),
            ):
                parameters = (ROOT_ID, "Note", 0, "", 2) if prefix else ("Note", 0, "", 2)
                plan = connection.execute(
                    f"EXPLAIN QUERY PLAN SELECT id FROM rotations WHERE {prefix}product=? AND deleted=? AND id>? ORDER BY id LIMIT ?",
                    parameters,
                ).fetchall()
                self.assertTrue(any(index in row[3] for row in plan), plan)
            for category, index in (
                (None, "rotation_product_recent"),
                (ROOT_ID, "rotation_category_recent"),
            ):
                for trashed in (0, 1):
                    prefix = "category_id=? AND " if category else ""
                    parameters = (*((category,) if category else ()), "Note", trashed, 2, 2, "", 2)
                    plan = connection.execute(
                        "EXPLAIN QUERY PLAN SELECT id FROM rotations WHERE "
                        + prefix
                        + "product=? AND deleted=? AND recent_ticks<=? AND (recent_ticks<? OR id>?) "
                        "ORDER BY recent_ticks DESC,id LIMIT ?",
                        parameters,
                    ).fetchall()
                    self.assertTrue(
                        any(index in row[3] and "recent_ticks<?" in row[3] for row in plan), plan
                    )
                    self.assertFalse(any("TEMP B-TREE" in row[3] for row in plan), plan)

    def test_rotation_sort_ticks_keep_offsets_and_seventh_fractional_digit(self):
        from custom_components.vestahome.library_recent import rotation_ticks

        local = "1969-12-31T20:59:59.9999999-03:00"
        utc = "1969-12-31T23:59:59.9999999Z"
        with closing(self.repository.database._connect(readonly=True)) as connection:
            rows = connection.execute(
                "WITH timestamps(timestamp) AS (VALUES (?),(?),(?),(?)) SELECT "
                + rotation_ticks("timestamp")
                + " FROM timestamps",
                (local, utc, "1970-01-01T00:00:00+00:00", "1970-01-01T00:00:00.0000001Z"),
            ).fetchall()
        self.assertEqual(rows, [(-1,), (-1,), (0,), (1,)])

    def test_exact_name_review_is_revision_product_and_owner_scoped(self):
        source = self.create("alice", private=True)
        saved = self.save("alice", source, name="Exact name")

        def lookup(actor, **overrides):
            policy = self.request(actor, "policy")
            args = dict(
                name=" exact NAME ",
                editing=None,
                revision=None,
                generation=policy["generation"],
                policy_revision=policy["policy_revision"],
            )
            return self.query(actor, "rotation_find_name", **(args | overrides))

        with patch(
            "custom_components.vestahome.rotation_queries.records.read",
            side_effect=AssertionError("Name lookup cannot hydrate a Rotation definition"),
        ):
            result = lookup("alice")
            self.assertEqual(result["entry"]["id"], saved["id"])
            self.assertEqual(result["entry"]["revision"], saved["revision"])
            self.assertNotIn("definition", result["entry"])
            self.assertIsNone(lookup("bob")["entry"])
            self.assertFalse(lookup("bob")["blocked"])
            opposite = lookup("alice", product="Note")
            self.assertFalse(opposite["blocked"])
            self.assertIsNone(opposite["entry"])
            self.assertIsNone(
                lookup("alice", editing=saved["id"], revision=saved["revision"])["entry"]
            )
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                lookup("bob", editing=saved["id"], revision=saved["revision"])
            with self.assertRaisesRegex(LibraryError, "stale_revision"):
                lookup("alice", editing=saved["id"], revision="999")
            with self.assertRaisesRegex(LibraryError, "connected_library_changed"):
                lookup("alice", generation="0")

    def test_compact_peer_moves_cover_seventy_three_distinct_records(self):
        board_folder = self.execute("admin", "add_category", {"name": "Board destination"})
        rotation_folder = str(uuid4())
        self.execute(
            "alice",
            "rotation_add_category",
            {"identity": rotation_folder, "name": "Rotation destination", "parent": ROOT_ID},
        )
        boards = [self.create(name=f"Board {index}") for index in range(73)]
        rotations = [
            self.save("alice", boards[index], name=f"Rotation {index}") for index in range(73)
        ]
        for kind, command, destination, records in (
            ("boards", "move", board_folder["references"][0][0], boards),
            ("rotations", "rotation_move", rotation_folder, rotations),
        ):
            with self.subTest(kind=kind):
                before = self.request("alice", "policy")
                for row in records:
                    self.execute(
                        "alice", command, self.item_arguments(row) | {"category_id": destination}
                    )
                after = self.request("alice", "policy")
                arguments = dict(
                    collection=after["collection"],
                    base_generation=before["generation"],
                    generation=after["generation"],
                    policy_revision=after["policy_revision"],
                )
                self.assertIsNone(self.request("alice", "library_peer_delta", **arguments)["delta"])
                delta = self.request(
                    "alice", "library_peer_delta", compact_moves=True, **arguments
                )["delta"]
                self.assertEqual(delta["entries"], [])
                self.assertEqual(delta["moves"]["kind"], kind)
                expected = [
                    dict(
                        id=row["id"],
                        revision=str(int(row["revision"]) + 1),
                        category_id=destination,
                    )
                    for row in records
                ]
                self.assertCountEqual(delta["moves"]["rows"], expected)
                if kind == "rotations":
                    negotiated = self.request(
                        "alice",
                        "library_peer_delta",
                        compact_moves=True,
                        rotation_metadata=True,
                        **arguments,
                    )["delta"]
                    self.assertEqual(negotiated, delta)

    def test_observation_proves_only_consecutive_committed_board_moves(self):
        source = self.create(name="Movable board")
        rotation = self.save("alice", source)
        category = self.execute("admin", "add_category", {"name": "Move destination"})
        destination = category["references"][0][0]
        before = self.request("alice", "policy")
        self.execute("alice", "move", self.item_arguments(source) | {"category_id": destination})
        args = dict(
            limit=256,
            cursor=None,
            tags=[],
            match_all=False,
            trashed=False,
            observation_policy_revision=before["policy_revision"],
        )
        observed = self.query("alice", "rotation_items", **args)
        self.assertEqual(observed["move_floors"]["boards"], before["generation"])
        folder = str(uuid4())
        self.execute(
            "alice",
            "rotation_add_category",
            {"identity": folder, "name": "Rotations destination", "parent": ROOT_ID},
        )
        before_rotation = self.request("alice", "policy")
        self.execute(
            "alice",
            "rotation_move",
            self.item_arguments(rotation) | {"category_id": folder},
        )
        observed = self.query("alice", "rotation_items", **args)
        self.assertEqual(observed["move_floors"]["rotations"], before_rotation["generation"])
        self.assertEqual(observed["move_floors"]["boards"], observed["generation"])
        self.create(name="Different write")
        observed = self.query("alice", "rotation_items", **args)
        self.assertTrue(
            all(floor == observed["generation"] for floor in observed["move_floors"].values())
        )

    def test_shared_rotation_folders_invalidate_both_rails_once_after_commit(self):
        signals = []
        self.repository._refresh_notify = signals.append

        def write(scope, command, **arguments):
            request = dict(
                **scope, command=command, arguments=arguments, generation=self.generation()
            )
            token = self.request("controller", "prepare", **request)["token"]
            execute = dict(request, token=token, confirmed=True)
            signals.clear()
            with patch.object(self.repository, "_before_commit", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    self.request("controller", "execute", **execute)
            self.assertEqual(signals, [])
            receipt = self.request("controller", "execute", **execute)
            self.assertEqual(self.request("controller", "execute", **execute), receipt)
            self.assertEqual(signals, [("library", "note_library")])

        for scope in ({}, {"product": "Note"}):
            folder = str(uuid4())
            write(scope, "rotation_add_category", identity=folder, name="Shared", parent=ROOT_ID)
            write(
                scope,
                "rotation_update_category",
                identity=folder,
                name="Renamed",
                revision="1",
                parent=ROOT_ID,
            )
            for product, frame in (
                ("Flagship", LogicalMessage.blank()),
                ("Note", NoteMessage.blank()),
            ):
                definition = BoardRotation(
                    tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2)),
                    product=product,
                )
                arguments = dict(
                    identity=str(uuid4()),
                    revision="0",
                    category_id=folder,
                    name=f"{product} {folder}",
                    definition=rotation_json.to_data(definition),
                )
                request = dict(
                    command="rotation_save", arguments=arguments, generation=self.generation()
                )
                if product == "Note":
                    request["product"] = product
                token = self.request("controller", "prepare", **request)["token"]
                self.request("controller", "execute", token=token, confirmed=False, **request)
            write(scope, "rotation_delete_category", identity=folder, revision="2")
            for product in ("Flagship", "Note"):
                page = self.query(
                    "controller",
                    "rotation_items",
                    product=product,
                    limit=64,
                    cursor=None,
                    tags=[],
                    trashed=False,
                    match_all=False,
                )
                self.assertTrue(page["entries"])
                self.assertTrue(all(row["category_id"] == ROOT_ID for row in page["entries"]))

    def test_passive_rotation_lifecycle_proves_revisions_visibility_and_shared_folders(self):
        def commit(command, arguments, scope, actor="controller"):
            request = dict(
                **scope, command=command, arguments=arguments, generation=self.generation()
            )
            token = self.request(actor, "prepare", **request)["token"]
            return self.request(actor, "execute", token=token, confirmed=True, **request)

        def peer(base, scope, actor="controller", **changes):
            policy = self.request(actor, "policy")
            args = dict(
                **scope,
                collection=policy["collection"],
                generation=policy["generation"],
                base_generation=base,
                policy_revision=policy["policy_revision"],
                rotation_metadata=True,
                compact_moves=True,
            )
            return self.request(actor, "library_peer_delta", **(args | changes))["delta"]

        note, flagship = {"product": "Note"}, {}
        base = self.generation()
        folder = str(uuid4())
        commit("rotation_add_category", dict(identity=folder, name="Shared", parent=ROOT_ID), note)
        for scope in (note, flagship):
            delta = peer(base, scope)
            self.assertEqual(delta["rotations"], [])
            self.assertEqual(
                delta["rotation_categories"],
                [dict(id=folder, name="Shared", parent=ROOT_ID, revision="1")],
            )

        for product, frame, scope in (
            ("Flagship", LogicalMessage.blank(), flagship),
            ("Note", NoteMessage.blank(), note),
        ):
            with self.subTest(product=product):
                definition = rotation_json.to_data(
                    BoardRotation(
                        tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2)),
                        product=product,
                    )
                )
                targets = []
                for suffix in ("visible", "private"):
                    identity = str(uuid4())
                    commit(
                        "rotation_save",
                        dict(
                            identity=identity,
                            revision="0",
                            category_id=folder,
                            name=f"{product} {suffix}",
                            definition=definition,
                            private=suffix == "private",
                        ),
                        scope,
                        actor="alice",
                    )
                    targets.append(dict(identity=identity, revision="1"))
                base = self.generation()
                commit("rotation_delete_selected", dict(targets=targets), scope, actor="alice")
                rows = peer(base, scope, actor="alice")["rotations"]
                self.assertEqual([row["id"] for row in rows], [row["identity"] for row in targets])
                self.assertTrue(all(row["trashed"] and row["revision"] == "2" for row in rows))
                self.assertTrue(all("definition" not in row for row in rows))
                self.assertIsNone(peer(base, scope, actor="bob"))
                self.assertIsNone(peer(base, scope, policy_revision="0"))
                self.assertIsNone(peer(base, flagship if scope else note))

                base = self.generation()
                commit(
                    "rotation_restore_selected",
                    dict(targets=[dict(row, revision="2") for row in targets]),
                    scope,
                    actor="alice",
                )
                folders = peer(base, scope, actor="alice")["rotation_categories"]
                self.assertEqual(folders, [])
                rows = peer(base, scope, actor="alice")["rotations"]
                self.assertTrue(all(not row["trashed"] and row["revision"] == "3" for row in rows))

        base = self.generation()
        commit(
            "rotation_update_category",
            dict(identity=folder, name="Renamed", parent=ROOT_ID, revision="1"),
            note,
        )
        for scope in (note, flagship):
            self.assertEqual(
                peer(base, scope)["rotation_categories"],
                [dict(id=folder, name="Renamed", parent=ROOT_ID, revision="2")],
            )
        self.create(name="Unrelated Board change")
        self.assertIsNone(peer(base, note))

    def test_first_preview_uses_exact_revision_and_policy_across_board_writes(self):
        source = self.create(name="Preview source")
        rotation = self.save("alice", source)
        before = self.request("alice", "policy")
        self.create(name="Unrelated board")
        after = self.request("alice", "policy")
        self.assertNotEqual(before["generation"], after["generation"])
        args = dict(
            identity=rotation["id"],
            preview_revision=rotation["revision"],
            policy_revision=before["policy_revision"],
        )
        self.assertEqual(
            self.query("alice", "rotation_get", **args),
            dict(policy_revision=before["policy_revision"], entry=rotation),
        )
        changed = args | {"preview_revision": str(int(rotation["revision"]) + 1)}
        self.assertIsNone(self.query("alice", "rotation_get", **changed)["entry"])
        denied = args | {"policy_revision": str(int(before["policy_revision"]) + 1)}
        with self.assertRaises(LibraryError) as failure:
            self.query("alice", "rotation_get", **denied)
        self.assertEqual(failure.exception.code, "connected_unauthorized")

    def test_observed_catalog_and_presented_previews_are_bound_to_current_policy(self):
        source = self.create(name="Preview source")
        rotations = [
            self.save("alice", source, name=f"Preview rotation {index}") for index in range(3)
        ]
        policy = self.request("alice", "policy")
        args = dict(
            limit=256,
            cursor=None,
            tags=[],
            match_all=False,
            trashed=False,
            observation_policy_revision=policy["policy_revision"],
        )
        self.create(name="First unrelated Board")
        observed = self.query("alice", "rotation_items", **args)
        self.assertEqual(observed["observation_policy_revision"], policy["policy_revision"])
        self.assertEqual(observed["generation"], observed["categories"]["generation"])
        self.assertNotEqual(observed["generation"], policy["generation"])
        self.assertEqual(
            {row["id"] for row in observed["entries"]}, {row["id"] for row in rotations}
        )
        for index, rotation in enumerate(rotations):
            self.create(name=f"Unrelated Board {index}")
            preview = self.query(
                "alice",
                "rotation_get",
                identity=rotation["id"],
                preview_revision=rotation["revision"],
                policy_revision=policy["policy_revision"],
                presentation=True,
            )
            self.assertEqual(preview["entry"]["definition"], rotation["definition"])
            self.assertEqual(
                len(preview["entry"]["occurrences"]), len(rotation["definition"]["entries"])
            )
        denied = args | {"observation_policy_revision": str(int(policy["policy_revision"]) + 1)}
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.query("alice", "rotation_items", **denied)

    def test_exact_occurrence_presentation_authorizes_private_source_before_loading_its_frame(self):
        from custom_components.vestahome import rotation_records
        from custom_components.vestahome.connected_library_records import ConnectedRecords
        from custom_components.vestahome.domain.library import SAVED_CATEGORY_ID
        from custom_components.vestahome.domain.saved_rotation import SavedRotation

        access = self.authority.capture(self.actors["alice"])
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            with self.subTest(product=product):
                scope = {"product": product} if product == "Note" else {}
                arguments = dict(
                    name=f"{product} private source",
                    category_id=SAVED_CATEGORY_ID,
                    message=frame.to_data(),
                    private=True,
                )
                request = dict(
                    **scope,
                    command="create",
                    arguments=arguments,
                    generation=self.generation(),
                )
                token = self.request("alice", "prepare", **request)["token"]
                created = self.request("alice", "execute", token=token, confirmed=False, **request)
                source = UUID(created["references"][0][0])
                saved = SavedRotation(
                    str(uuid4()),
                    f"{product} retained Rotation",
                    BoardRotation(
                        tuple(RotationEntry(uuid4(), source, frame) for _ in range(2)),
                        product=product,
                    ),
                    owner_group=access.principal.group,
                    revision=1,
                )

                def retain(catalog, saved=saved):
                    # A saved capture is readable independently of the current source.
                    rotation_records.write(
                        catalog.records, saved, creator="alice", lineage=saved.id
                    )

                self.repository._transaction(
                    retain, write=True, access=access, before_commit=access.check
                )
                fields = dict(**scope, identity=saved.id, presentation=True)
                with patch.object(
                    ConnectedRecords, "item", side_effect=AssertionError("Private frame decoded")
                ):
                    blocked = self.query("bob", "rotation_get", **fields)
                self.assertEqual(blocked["definition"], rotation_json.to_data(saved.definition))
                self.assertEqual(len(blocked["occurrences"]), len(saved.definition.entries))
                self.assertTrue(
                    all(
                        "source_name" not in row and not row["private"]
                        for row in blocked["occurrences"]
                    )
                )
                admitted = self.query("alice", "rotation_get", **fields)
                self.assertEqual(len(admitted["occurrences"]), len(saved.definition.entries))
                self.assertTrue(
                    all(
                        row["source_name"] == arguments["name"] and row["private"]
                        for row in admitted["occurrences"]
                    )
                )

    def test_exact_view_and_lifecycle_admit_private_rotation_before_loading_definition(self):
        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            with self.subTest(product=product):
                scope = {"product": product} if product == "Note" else {}
                value = dict(
                    identity=str(uuid4()),
                    revision="0",
                    category_id=ROOT_ID,
                    name=f"{product} private Rotation",
                    definition=rotation_json.to_data(
                        BoardRotation(
                            tuple(RotationEntry(uuid4(), BLANK_SOURCE_ID, frame) for _ in range(2)),
                            product=product,
                        )
                    ),
                    private=True,
                )
                create = dict(
                    **scope, command="rotation_save", arguments=value, generation=self.generation()
                )
                token = self.request("alice", "prepare", **create)["token"]
                self.request("alice", "execute", **create, token=token, confirmed=False)
                target = dict(identity=value["identity"], revision="1")
                delete = dict(
                    **scope,
                    command="rotation_delete",
                    arguments=target,
                    generation=self.generation(),
                )
                with patch(
                    "custom_components.vestahome.rotation_records.read",
                    side_effect=AssertionError("Unauthorized Rotation decoded"),
                ):
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        self.query("bob", "rotation_get", **scope, identity=target["identity"])
                    policy_revision = self.request("bob", "policy")["policy_revision"]
                    for identity, revision in (
                        (target["identity"], "1"),
                        (target["identity"], "4"),
                        (str(uuid4()), "1"),
                    ):
                        preview = self.query(
                            "bob",
                            "rotation_get",
                            **scope,
                            identity=identity,
                            preview_revision=revision,
                            policy_revision=policy_revision,
                        )
                        self.assertEqual(preview, dict(policy_revision=policy_revision, entry=None))
                    stale = self.query(
                        "alice",
                        "rotation_get",
                        **scope,
                        identity=target["identity"],
                        preview_revision="4",
                        policy_revision=self.request("alice", "policy")["policy_revision"],
                    )
                    self.assertIsNone(stale["entry"])
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        self.request("bob", "prepare", **delete)
                    token = self.request("alice", "prepare", **delete)["token"]
                self.request("alice", "execute", **delete, token=token, confirmed=False)
                target["revision"] = "2"
                with patch(
                    "custom_components.vestahome.rotation_records.read",
                    side_effect=AssertionError("Unauthorized archived Rotation decoded"),
                ):
                    for action in ("rotation_restore", "rotation_purge"):
                        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                            self.request(
                                "bob",
                                "prepare",
                                **scope,
                                command=action,
                                arguments=target,
                                generation=self.generation(),
                            )

    def test_rotation_source_admission_binds_product_and_visibility_in_shared_category(self):
        from custom_components.vestahome.connected_library_commands import ConnectedCommands
        from custom_components.vestahome.connected_library_records import ConnectedRecords
        from custom_components.vestahome.domain.library import SAVED_CATEGORY_ID
        from custom_components.vestahome.rotation_commands import RotationCommands

        for product, frame in (("Flagship", LogicalMessage.blank()), ("Note", NoteMessage.blank())):
            with self.subTest(product=product):
                scope = {"product": product} if product == "Note" else {}
                create = dict(
                    **scope,
                    command="create",
                    arguments=dict(
                        name=f"{product} source",
                        category_id=SAVED_CATEGORY_ID,
                        message=frame.to_data(),
                        private=True,
                    ),
                    generation=self.generation(),
                )
                token = self.request("alice", "prepare", **create)["token"]
                receipt = self.request("alice", "execute", **create, token=token, confirmed=False)
                identity, revision = receipt["references"][0]
                other = "Note" if product == "Flagship" else "Flagship"

                def admitted(actor, requested, worker_product, shared_category, identity=identity):
                    access = self.authority.capture(self.actors[actor])

                    def check(catalog):
                        owner = ConnectedCommands(
                            catalog, access, new_id=self.repository.new_id, now=self.repository.now
                        )
                        with owner.records.shared_category_scope(shared_category):
                            (source,) = RotationCommands(owner)._source_ownerships(
                                [identity], requested
                            )
                            return source

                    with self.repository.board_scope(worker_product):
                        return self.repository._transaction(check, access=access)

                with patch.object(
                    ConnectedRecords, "item", side_effect=AssertionError("Source frame decoded")
                ):
                    for category in (None, SAVED_CATEGORY_ID):
                        self.assertTrue(admitted("alice", product, other, category).private)
                        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                            admitted("bob", product, other, category)
                        with self.assertRaisesRegex(LibraryError, "unavailable_rotation_source"):
                            admitted("alice", other, other, category)
                delete = dict(
                    **scope,
                    command="delete",
                    arguments=dict(identity=identity, revision=revision),
                    generation=self.generation(),
                )
                token = self.request("alice", "prepare", **delete)["token"]
                self.request("alice", "execute", **delete, token=token, confirmed=False)
                with self.assertRaisesRegex(LibraryError, "unavailable_rotation_source"):
                    admitted("alice", product, product, None)

    def test_storage_diagnostics_report_counts_and_exact_owned_file_sizes(self):
        active = self.create(name="Active fixture")
        deleted = self.create(name="Deleted fixture")
        self.save("alice", active, name="Active rotation")
        rotation = self.save("alice", active, name="Deleted rotation")
        self.execute("alice", "delete", self.item_arguments(deleted))
        self.execute("alice", "rotation_delete", self.item_arguments(rotation))
        audit = AttributionStore(self.directory / "action-attribution.sqlite3")
        audit.record("synthetic", (("create", "private-subject", "private-actor"),))
        (self.directory / "unrelated").write_bytes(b"not a diagnostic store")
        value = snapshot(self.repository.database, audit)
        self.assertEqual(value["boards"], (1, 1))
        self.assertEqual(value["rotations"], (1, 1))
        self.assertEqual(value["attribution"]["used"], 1)
        self.assertEqual(value["stores"]["library"], self.repository.database._path.stat().st_size)
        self.assertEqual(
            value["total_bytes"],
            self.repository.database._path.stat().st_size
            + audit.path.stat().st_size
            + (self.directory / "roles.sqlite3").stat().st_size,
        )
        self.assertEqual(
            set(value["stores"]), {"library", "publication", "attribution", "settings", "roles"}
        )
        self.assertNotIn("private", json.dumps(value))
        self.assertFalse((self.directory / "templates.sqlite3").exists())

    def test_diagnostic_versions_use_live_store_identity_and_leave_missing_stores_absent(self):
        from custom_components.vestahome.content_backup import CONTENT_STORES
        from custom_components.vestahome.history_repository import APPLICATION_ID

        publication = self.directory / CONTENT_STORES["publication"]
        settings = self.directory / CONTENT_STORES["settings"]
        library = self.repository.database
        with closing(sqlite3.connect(publication, autocommit=True)) as connection:
            connection.execute("PRAGMA user_version=73")
            self.assertIsNone(snapshot(library, None)["versions"]["publication"])
            connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
            versions = snapshot(library, None)["versions"]
            self.assertEqual(versions["publication"], 73)
            self.assertEqual(versions["settings"], "missing")
            self.assertFalse(settings.exists())
            connection.execute("PRAGMA user_version=0")
            self.assertEqual(snapshot(library, None)["versions"]["publication"], 0)
        publication.write_bytes(b"unreadable")
        self.assertIsNone(snapshot(library, None)["versions"]["publication"])
        self.assertIsInstance(versions["library"], int)
        self.assertIsInstance(versions["roles"], int)

    def test_category_creation_and_ordering_recover_without_actor_stamps(self):
        folder = self.execute("admin", "add_category", {"name": "Order fixtures"})
        category = folder["references"][0][0]
        boards = [
            self.execute(
                "alice",
                "create",
                dict(name=name, category_id=category, message=self.message, private=False),
            )["references"][0][0]
            for name in ("First board", "Second board")
        ]
        category_rows = self.request("admin", "categories")["entries"]
        category_order = [category] + [row["id"] for row in category_rows if row["id"] != category]
        rotation_category = str(uuid4())
        collection = self.request("admin", "policy")["collection"]
        audit = AttributionStore(self.directory / "action-attribution.sqlite3")
        audit.record(collection, (("create", f"record:{boards[0]}:1", "alice"),))
        before = audit.snapshot()

        for actor, command, arguments in (
            ("admin", "reorder_categories", {"identities": category_order}),
            ("admin", "reorder_items", {"category_id": category, "identities": boards}),
            ("alice", "add_category", {"name": "New Board category"}),
            (
                "alice",
                "rotation_add_category",
                {"identity": rotation_category, "name": "New Rotation category", "parent": ROOT_ID},
            ),
        ):
            with self.subTest(command=command):
                if command.startswith("reorder_"):
                    arguments = arguments | {"generation": self.generation()}
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        self.prepare("alice", command, arguments)
                prepared, generation = self.prepare(actor, command, arguments)
                payload = json.dumps(
                    dict(
                        version=2,
                        op="execute",
                        command=command,
                        arguments=arguments,
                        generation=generation,
                        collection=collection,
                        token=prepared["token"],
                        confirmed=False,
                    )
                )
                with (
                    patch("custom_components.vestahome.attribution_store.LIMIT", 1),
                    patch.object(audit, "attach", side_effect=AssertionError("Unrelated store")),
                ):
                    result = json.loads(
                        dispatch(
                            self.repository,
                            self.authority,
                            self.actors[actor],
                            payload,
                            Fence(),
                            audit,
                        )
                    )["result"]
                self.assertGreater(int(self.generation()), int(generation))
                self.assertEqual(self.request(actor, "reconcile", token=prepared["token"]), result)
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.request("bob", "reconcile", token=prepared["token"])
                self.assertEqual(audit.snapshot(), before)

    def test_category_names_keep_authorization_and_receipts_without_actor_stamps(self):
        board_category = self.execute("admin", "add_category", {"name": "Board folder"})
        rotation_folder = str(uuid4())
        self.execute(
            "admin",
            "rotation_add_category",
            dict(identity=rotation_folder, parent=ROOT_ID, name="Rotation folder"),
        )
        identity, revision = board_category["references"][0]
        collection = self.request("admin", "policy")["collection"]
        audit = AttributionStore(self.directory / "action-attribution.sqlite3")
        audit.record(collection, (("create", "existing-author", "alice"),))
        before = audit.snapshot()
        for command, arguments in (
            ("rename_category", dict(identity=identity, revision=revision, name="Boards renamed")),
            (
                "rotation_update_category",
                dict(
                    identity=rotation_folder, revision="1", name="Rotations renamed", parent=ROOT_ID
                ),
            ),
        ):
            with self.subTest(command=command):
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.prepare("alice", command, arguments)
                prepared, generation = self.prepare("admin", command, arguments)
                payload = json.dumps(
                    dict(
                        version=2,
                        op="execute",
                        command=command,
                        arguments=arguments,
                        generation=generation,
                        collection=collection,
                        token=prepared["token"],
                        confirmed=False,
                    )
                )
                with (
                    patch("custom_components.vestahome.attribution_store.LIMIT", 1),
                    patch.object(audit, "attach", side_effect=AssertionError("Unrelated store")),
                ):
                    result = json.loads(
                        dispatch(
                            self.repository,
                            self.authority,
                            self.actors["admin"],
                            payload,
                            Fence(),
                            audit,
                        )
                    )["result"]
                self.assertEqual(
                    self.request("admin", "reconcile", token=prepared["token"]), result
                )
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.request("alice", "reconcile", token=prepared["token"])
                self.assertEqual(audit.snapshot(), before)

    def test_board_and_rotation_category_moves_reconcile_with_full_attribution_store(self):
        board = self.create()
        rotation = self.save("alice", board)
        board_folder = self.execute("alice", "add_category", {"name": "Move boards"})
        rotation_folder = str(uuid4())
        self.execute(
            "admin",
            "rotation_add_category",
            dict(identity=rotation_folder, parent=ROOT_ID, name="Move rotations"),
        )
        collection = self.request("alice", "policy")["collection"]
        audit = AttributionStore(self.directory / "action-attribution.sqlite3")
        audit.record(collection, (("create", f"record:{board['id']}:1", "alice"),))
        before = audit.snapshot()
        for command, row, destination in (
            ("move", board, board_folder["references"][0][0]),
            ("rotation_move", rotation, rotation_folder),
        ):
            with self.subTest(command=command):
                arguments = self.item_arguments(row) | {"category_id": destination}
                prepared, generation = self.prepare("alice", command, arguments)
                payload = json.dumps(
                    dict(
                        version=2,
                        op="execute",
                        command=command,
                        arguments=arguments,
                        generation=generation,
                        collection=collection,
                        token=prepared["token"],
                        confirmed=False,
                    )
                )
                with (
                    patch("custom_components.vestahome.attribution_store.LIMIT", 1),
                    patch.object(audit, "attach", side_effect=AssertionError("Unrelated store")),
                ):
                    result = json.loads(
                        dispatch(
                            self.repository,
                            self.authority,
                            self.actors["alice"],
                            payload,
                            Fence(),
                            audit,
                        )
                    )["result"]
                    self.assertEqual(
                        self.request("alice", "reconcile", token=prepared["token"]), result
                    )
                    with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                        self.request("bob", "reconcile", token=prepared["token"])
                self.assertEqual(audit.snapshot(), before)

    def test_retention_keeps_superseded_rotation_revision_while_receipt_is_retained(self):
        board = self.create()
        saved = self.save("alice", board)
        folder = str(uuid4())
        self.execute(
            "admin", "rotation_add_category", dict(identity=folder, parent=ROOT_ID, name="Move")
        )
        self.execute("alice", "rotation_move", self.item_arguments(saved) | {"category_id": folder})
        collection = self.request("alice", "policy")["collection"]
        identity = saved["id"]
        expired = str(uuid4())
        rows = (
            (collection, "rotation_move", expired, "alice"),
            (collection, "rotation_move", f"record:{identity}:1", "alice"),
            (collection, "rotation_move", f"record:{identity}:2", "alice"),
            (collection, "rotation_delete", f"record:{identity}:1", "alice"),
        )
        self.assertEqual(
            _library_retention_keys(self.directory, self.repository.validate_startup(), rows),
            ((collection, "rotation_move", expired),),
        )

    def test_active_native_rotation_reads_do_not_scan_deletion_attribution(self):
        board = self.create()
        saved = self.save("alice", board, board)
        for operation, fields in self._native_rotation_read_cases(saved, deleted=False):
            with self.subTest(operation=operation):
                expected = self.query("controller", operation, **fields)
                attribution = Mock()
                attribution.snapshot.side_effect = AssertionError(
                    "Active read scanned deletion attribution"
                )
                self.assertEqual(
                    self._native_rotation_read(operation, fields, attribution), expected
                )
                attribution.snapshot.assert_not_called()

    def test_deleted_native_rotation_reads_keep_deletion_attribution(self):
        board = self.create()
        saved = self.save("alice", board, board)
        self.execute("alice", "rotation_delete", self.item_arguments(saved))
        for operation, fields in self._native_rotation_read_cases(saved, deleted=True):
            with self.subTest(operation=operation):
                expected = self.query("controller", operation, **fields)
                attribution = Mock()
                attribution.snapshot.return_value = []
                self.assertEqual(
                    self._native_rotation_read(operation, fields, attribution), expected
                )
                attribution.snapshot.assert_called_once_with()

    @staticmethod
    def _native_rotation_read_cases(saved, *, deleted):
        return (
            ("rotation_get", dict(identity=saved["id"], presentation=True)),
            ("rotation_metadata", dict(identity=saved["id"])),
            (
                "rotation_items",
                dict(limit=10, cursor=None, trashed=deleted, tags=[], match_all=False),
            ),
        )

    def _native_rotation_read(self, operation, fields, attribution):
        policy = self.request("controller", "policy")
        payload = json.dumps(
            dict(version=2, op=operation, collection=policy["collection"], **fields)
        )
        return json.loads(
            dispatch(
                self.repository,
                self.authority,
                self.actors["controller"],
                payload,
                Fence(),
                attribution,
            )
        )["result"]

    def test_move_execute_rechecks_policy_without_an_intermediate_client_policy_read(self):
        self._assert_move_execute_authority_fence(revoked=False)

    def test_move_execute_rechecks_approval_without_an_intermediate_client_policy_read(self):
        self._assert_move_execute_authority_fence(revoked=True)

    def test_controller_move_rechecks_policy_after_immediate_prepared_intent(self):
        self._assert_move_execute_authority_fence(revoked=False, controller=True)

    def _assert_move_execute_authority_fence(self, *, revoked, controller=False):
        folder = str(uuid4())
        self.execute(
            "admin", "rotation_add_category", dict(identity=folder, parent=ROOT_ID, name="Fence")
        )
        board = self.create()
        saved = self.save("alice", board, board)
        args = self.item_arguments(saved) | {"category_id": folder}
        actor = "controller" if controller else "alice"
        policy = self.request(actor, "policy")
        prepared = self.request(
            actor,
            "prepare",
            command="rotation_move",
            arguments=args,
            generation=policy["generation"],
            collection=policy["collection"],
        )
        self.assertEqual(prepared["confirmation_required"], controller)
        value = self.roles.read()

        def change(current):
            computer = current["computers"]["alice"]
            if revoked:
                computer["approved"] = False
            else:
                current["groups"][computer["group"]] = "Owner"

        self.roles.change(value["revision"], change, lambda: None)
        with self.assertRaisesRegex(
            LibraryError, "connected_unauthorized|connected_policy_changed"
        ):
            # Explicit collection prevents the fixture from issuing a policy read.
            self.request(
                actor,
                "execute",
                collection=policy["collection"],
                command="rotation_move",
                arguments=args,
                generation=policy["generation"],
                token=prepared["token"],
                confirmed=controller,
                delta=1,
            )
        current = self.query("admin", "rotation_get", identity=saved["id"])
        self.assertEqual(current["revision"], saved["revision"])
        self.assertEqual(current["category_id"], ROOT_ID)
        self.assertEqual(self.request("admin", "policy")["generation"], policy["generation"])

    def test_pruned_rotation_category_move_preserves_definition_and_save_minimum(self):
        folder = str(uuid4())
        self.execute(
            "admin", "rotation_add_category", dict(identity=folder, parent=ROOT_ID, name="Pruned")
        )
        for remaining in (0, 1):
            with self.subTest(remaining=remaining):
                removed = self.create(name=f"Removed {remaining}")
                kept = self.create(name=f"Kept {remaining}") if remaining else removed
                saved = self.save("alice", removed, kept, name=f"Pruned {remaining}", tags=["Keep"])
                self.execute("alice", "delete", self.item_arguments(removed))
                before = self.query("alice", "rotation_get", identity=saved["id"])
                self.assertEqual(len(before["definition"]["entries"]), remaining)
                args = self.item_arguments(before) | {"category_id": folder}
                with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                    self.prepare("bob", "rotation_move", args)
                self.execute("alice", "rotation_move", args)
                after = self.query("alice", "rotation_get", identity=saved["id"])
                self.assertEqual(after["definition"], before["definition"])
                self.assertEqual(after["category_id"], folder)
                self.assertEqual(after["tags"], before["tags"])
                self.assertEqual(int(after["revision"]), int(before["revision"]) + 1)
                with self.assertRaisesRegex(LibraryError, "stale_revision"):
                    self.prepare("alice", "rotation_move", args)
                with self.assertRaisesRegex(LibraryError, "empty_rotation"):
                    self.prepare(
                        "alice",
                        "rotation_save",
                        self.item_arguments(after)
                        | {
                            "name": after["name"],
                            "category_id": folder,
                            "definition": after["definition"],
                        },
                    )

    def test_pruned_rotation_name_category_edit_preserves_retained_content_and_minimum(self):
        folder = str(uuid4())
        self.execute(
            "admin",
            "rotation_add_category",
            dict(identity=folder, parent=ROOT_ID, name="Metadata edits"),
        )
        for remaining in (0, 1):
            removed = self.create(name=f"Metadata removed {remaining}")
            kept = self.create(name=f"Metadata kept {remaining}") if remaining else removed
            saved = self.save("alice", removed, kept, name=f"Metadata {remaining}", tags=["Keep"])
            self.execute("alice", "delete", self.item_arguments(removed))
            before = self.query("alice", "rotation_get", identity=saved["id"])
            args = self.item_arguments(before) | {
                "name": before["name"] + " renamed",
                "category_id": folder,
                "definition": before["definition"],
                "private": before["private"],
            }
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.prepare("bob", "rotation_save", args)
            self.execute("alice", "rotation_save", args)
            after = self.query("alice", "rotation_get", identity=saved["id"])
            for key in ("id", "definition", "tags", "private", "created_utc", "ownership"):
                self.assertEqual(after[key], before[key], key)
            self.assertEqual(after["name"], args["name"])
            self.assertEqual(after["category_id"], folder)
            with self.assertRaisesRegex(LibraryError, "stale_revision"):
                self.prepare("alice", "rotation_save", args)
            changed = dict(after["definition"], frequency_minutes=2)
            with self.assertRaisesRegex(LibraryError, "empty_rotation"):
                self.prepare(
                    "alice",
                    "rotation_save",
                    args | self.item_arguments(after) | {"definition": changed},
                )
            with self.assertRaisesRegex(LibraryError, "empty_rotation"):
                self.prepare(
                    "alice", "rotation_save", args | {"identity": str(uuid4()), "revision": "0"}
                )

    def test_restore_available_name_does_not_count_namespace_and_keeps_original(self):
        board = self.create()
        saved = self.save("alice", board, name="Available original")
        self.execute("alice", "rotation_delete", self.item_arguments(saved))
        deleted = self.query("alice", "rotation_get", identity=saved["id"])
        prepared, generation = self.prepare(
            "alice", "rotation_restore", self.item_arguments(deleted)
        )
        original_connect = self.repository.database._connect
        statements = []

        def connect(*args, **kwargs):
            connection = original_connect(*args, **kwargs)
            connection.set_trace_callback(statements.append)
            return connection

        with patch.object(self.repository.database, "_connect", side_effect=connect):
            outcome = self.request(
                "alice",
                "execute",
                command="rotation_restore",
                arguments=self.item_arguments(deleted),
                generation=generation,
                token=prepared["token"],
                confirmed=False,
            )
        self.assertFalse(any("SELECT COUNT(*) FROM rotations" in sql for sql in statements))
        restored = self.query("alice", "rotation_get", identity=saved["id"])
        self.assertEqual(restored["name"], saved["name"])
        self.assertEqual(restored["definition"], saved["definition"])
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), outcome)

    def test_rotation_reads_resolve_the_owners_display_profile_without_changing_records(self):
        board = self.create()
        rotations = [
            self.save("alice", board, name=name) for name in ("First Codex", "Second Codex")
        ]
        value = self.roles.read()
        group = value["computers"]["alice"]["group"]

        def customize(current):
            current.setdefault("customizations", {})[group] = dict(
                name="Codex", accent="#3B82F6", preview="Realistic"
            )

        self.roles.change(value["revision"], customize, lambda: None)
        generation = self.generation()
        for actor in ("alice", "controller"):
            for operation in ("rotation_get", "rotation_metadata"):
                row = self.query(actor, operation, identity=rotations[0]["id"])
                self.assertEqual((row["author"], row["author_accent"]), ("Codex", "#3B82F6"))
                self.assertEqual(row["revision"], rotations[0]["revision"])
            for operation, fields in (
                ("rotation_items", dict(tags=[], match_all=True, limit=20, cursor=None)),
                (
                    "rotation_get_batch",
                    dict(identities=[row["id"] for row in rotations], generation=generation),
                ),
            ):
                result = self.query(actor, operation, **fields)
                self.assertEqual(len(result["entries"]), 2)
                for row in result["entries"]:
                    self.assertEqual((row["author"], row["author_accent"]), ("Codex", "#3B82F6"))
        self.assertEqual(self.generation(), generation)

    def test_category_only_move_keeps_content_and_recovers_the_exact_receipt(self):
        folder = str(uuid4())
        self.execute(
            "admin", "rotation_add_category", dict(identity=folder, parent=ROOT_ID, name="Move")
        )
        board = self.create()
        saved = self.save("alice", board, board, tags=["evening"])
        args = self.item_arguments(saved) | {"category_id": folder}
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("bob", "rotation_move", args)
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.prepare("alice", "rotation_move", args | {"revision": "2"})
        with self.assertRaisesRegex(LibraryError, "unknown_rotation_category"):
            self.prepare("alice", "rotation_move", args | {"category_id": str(uuid4())})

        prepared, generation = self.prepare("alice", "rotation_move", args)
        envelope = dict(
            command="rotation_move",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        with self.assertRaisesRegex(LibraryError, "operation_mismatch"):
            self.request(
                "alice", "execute", **(envelope | {"arguments": args | {"category_id": ROOT_ID}})
            )
        with patch(
            "custom_components.vestahome.rotation_records.write",
            side_effect=AssertionError(
                "Category move must not rebuild indexes or create an archive"
            ),
        ):
            result = self.request("alice", "execute", **envelope, delta=1)
        self.assertEqual(result["references"], [[saved["id"], "2"]])
        self.assertTrue(result["delta"]["definition_unchanged"])
        self.assertEqual(result["delta"]["rotations"][0]["category_id"], folder)
        current = self.query("alice", "rotation_get", identity=saved["id"])
        for name in ("definition", "tags", "private", "ownership", "name", "created_utc"):
            self.assertEqual(current[name], saved[name])
        self.assertEqual(
            self.request("alice", "reconcile", token=prepared["token"]),
            {key: value for key, value in result.items() if key != "delta"},
        )
        self.assertEqual(self.generation(), result["generation"])

    def test_saved_rotation_batch_rejects_stale_member_and_projects_deleted_summaries(self):
        board = self.create()
        targets = [
            self.item_arguments(self.save("alice", board, name=name))
            for name in ("Delete first", "Delete second")
        ]
        generation = self.generation()
        stale = [targets[0], dict(targets[1], revision="2")]
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.prepare("alice", "rotation_delete_selected", dict(targets=stale))
        self.assertEqual(self.generation(), generation)
        result = self.execute_with_delta("alice", "rotation_delete_selected", dict(targets=targets))
        self.assertEqual(result["affected"], 2)
        self.assertEqual(result["references"], [])
        self.assertEqual(int(result["generation"]), int(generation) + 1)
        rows = result["delta"]["rotations"]
        self.assertEqual([row["id"] for row in rows], [row["identity"] for row in targets])
        self.assertTrue(all(row["trashed"] and row["deleted_utc"] for row in rows))

    def test_rotation_restore_batch_rejects_stale_target_and_projects_exact_summaries(self):
        board = self.create()
        targets = []
        for name in ("Restore first", "Restore second"):
            rotation = self.save("alice", board, name=name)
            identity, revision = self.execute(
                "alice", "rotation_delete", self.item_arguments(rotation)
            )["references"][0]
            targets.append(dict(identity=identity, revision=revision))

        generation = self.generation()
        stale = [targets[0], dict(targets[1], revision="1")]
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.prepare("alice", "rotation_restore_selected", dict(targets=stale))
        self.assertEqual(self.generation(), generation)
        result = self.execute_with_delta(
            "alice", "rotation_restore_selected", dict(targets=targets)
        )
        self.assertEqual(result["references"], [])
        self.assertEqual(result["affected"], 2)
        self.assertEqual(result["delta"]["entries"], [])
        summaries = result["delta"]["rotations"]
        self.assertEqual([row["id"] for row in summaries], [row["identity"] for row in targets])
        self.assertTrue(all(not row["trashed"] for row in summaries))

    def test_rotation_purge_batch_rejects_stale_member_and_projects_exact_removals(self):
        board = self.create()
        targets = []
        for name in ("First purge", "Second purge"):
            rotation = self.save("alice", board, name=name)
            deleted = self.execute("alice", "rotation_delete", self.item_arguments(rotation))
            identity, revision = deleted["references"][0]
            targets.append(dict(identity=identity, revision=revision))

        generation = self.generation()
        stale = [targets[0], dict(targets[1], revision="1")]
        with self.assertRaisesRegex(LibraryError, "stale_revision"):
            self.prepare("alice", "rotation_purge_selected", dict(targets=stale))
        self.assertEqual(self.generation(), generation)
        result = self.execute_with_delta("alice", "rotation_purge_selected", dict(targets=targets))
        self.assertEqual(result["affected"], 2)
        self.assertEqual(result["references"], [])
        self.assertEqual(
            result["delta"]["removed"], [[item["identity"], item["revision"]] for item in targets]
        )

    def test_rotation_purge_retires_only_purged_display_stamps_and_keeps_original(self):
        board = self.create()
        rotation = self.save("alice", board)
        other = self.save("alice", board, name="Other rotation")
        deleted = self.execute("alice", "rotation_delete", self.item_arguments(rotation))
        identity, revision = deleted["references"][0]
        arguments = dict(targets=[dict(identity=identity, revision=revision)])
        collection = self.request("alice", "policy")["collection"]
        audit = AttributionStore(self.directory / "action-attribution.sqlite3")
        prepared, generation = self.prepare("alice", "rotation_purge_selected", arguments)
        deleted_key = f"record:{identity}:{revision}"
        other_key = f"record:{other['id']}:{other['revision']}"
        audit.record(
            collection,
            (
                ("rotation_delete", deleted_key, "alice"),
                ("rotation_save", other_key, "alice"),
            ),
        )
        payload = json.dumps(
            dict(
                version=2,
                op="execute",
                command="rotation_purge_selected",
                arguments=arguments,
                generation=generation,
                collection=collection,
                token=prepared["token"],
                confirmed=False,
            )
        )
        with patch("custom_components.vestahome.attribution_store.LIMIT", 2):
            result = json.loads(
                dispatch(
                    self.repository, self.authority, self.actors["alice"], payload, Fence(), audit
                )
            )["result"]
        self.assertEqual(result["affected"], 1)
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), result)
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.request("bob", "reconcile", token=prepared["token"])
        with closing(self.repository.database._connect(readonly=True)) as connection:
            for table in ("rotation_definitions", "rotation_sources", "rotation_tag_keys"):
                self.assertIsNone(
                    connection.execute(
                        f"SELECT 1 FROM {table} WHERE rotation_id=?", (identity,)
                    ).fetchone()
                )
            self.assertIsNotNone(
                connection.execute(
                    "SELECT 1 FROM rotation_definitions WHERE rotation_id=?", (other["id"],)
                ).fetchone()
            )
        self.assertIsNone(audit.resolve(collection, "rotation_delete", deleted_key))
        self.assertEqual(audit.resolve(collection, "rotation_save", other_key), "alice")

    def test_rotation_folder_rename_and_remove_project_member_counts(self):
        identity = str(uuid4())
        self.execute(
            "admin",
            "rotation_add_category",
            dict(identity=identity, parent=ROOT_ID, name="Delta folder"),
        )
        renamed = self.execute_with_delta(
            "admin",
            "rotation_update_category",
            dict(identity=identity, revision="1", parent=ROOT_ID, name="Renamed folder"),
        )
        self.assertEqual(renamed["delta"]["rotation_category"]["revision"], "2")
        board = self.create()
        self.execute(
            "alice",
            "rotation_save",
            dict(
                identity=str(uuid4()),
                revision="0",
                name="Folder member",
                category_id=identity,
                definition=self.definition(board),
            ),
        )
        removed = self.execute_with_delta(
            "admin",
            "rotation_delete_category",
            dict(identity=identity, revision="2"),
            confirmed=True,
        )
        self.assertEqual(removed["delta"]["rotation_category_counts"], dict(folders=0, rotations=1))

    def test_rotation_lifecycle_and_tags_project_only_the_affected_record(self):
        value = self.save("alice", self.create())
        for command, fields in (
            ("rotation_set_tags", {"tags": ["Sample"]}),
            ("rotation_delete", {}),
            ("rotation_restore", {}),
            ("rotation_delete", {}),
            ("rotation_purge", {}),
        ):
            with self.subTest(command=command):
                result = self.execute_with_delta(
                    "alice",
                    command,
                    dict(self.item_arguments(value), **fields),
                    confirmed=True,
                )
                delta = result["delta"]
                self.assertEqual(delta["entries"], [])
                if command == "rotation_purge":
                    self.assertNotIn("rotations", delta)
                else:
                    (value,) = delta["rotations"]

    def test_board_delete_delta_covers_pruned_rotations_and_keeps_single_board_receipt(self):
        board = self.create()
        rotation = self.save("alice", board)
        result = self.execute_with_delta(
            "alice", "set_privacy", dict(self.item_arguments(board), private=True)
        )
        self.assertNotIn("delta", result)
        updated = self.request("alice", "get", identity=board["id"])
        result = self.execute_with_delta("alice", "delete", self.item_arguments(updated))
        (deleted,) = result["delta"]["entries"]
        self.assertTrue(deleted["trashed"])
        self.assertEqual(result["references"], [[deleted["id"], deleted["revision"]]])
        (pruned,) = result["delta"]["rotations"]
        self.assertEqual(pruned["id"], rotation["id"])
        self.assertEqual(int(pruned["revision"]), int(rotation["revision"]) + 2)

    def test_saved_board_batch_projects_rotation_pruned_by_distinct_sources(self):
        board = self.create()
        other = self.create(name="Second source")
        survivor = self.create(name="Retained source")
        rotation = self.save("alice", board, board, other, survivor)
        args = dict(identities=[other["id"], board["id"]], generation=self.generation())
        with self.assertNoLogs(
            "custom_components.vestahome.connected_library_delta", level="DEBUG"
        ):
            result = self.execute_with_delta("alice", "delete_selected", args)
        self.assertEqual(result["affected"], 2)
        self.assertEqual(result["references"], [])
        delta = result["delta"]
        self.assertEqual({row["id"] for row in delta["entries"]}, set(args["identities"]))
        (pruned,) = delta["rotations"]
        self.assertEqual(pruned["id"], rotation["id"])
        self.assertFalse(pruned["available"])
        self.assertEqual(int(pruned["revision"]), int(rotation["revision"]) + 2)
        updated = self.query("alice", "rotation_get", identity=rotation["id"])
        self.assertEqual(updated["revision"], pruned["revision"])
        self.assertEqual(
            [entry["board"] for entry in updated["definition"]["entries"]], [survivor["id"]]
        )

    def test_saved_board_batch_with_too_many_pruned_rotations_keeps_receipt(self):
        board = self.create()
        for index in range(33):
            self.save("alice", board, name=f"Rotation {index}")
        args = dict(identities=[board["id"]], generation=self.generation())
        with self.assertLogs(
            "custom_components.vestahome.connected_library_delta", level="DEBUG"
        ) as logs:
            result = self.execute_with_delta("alice", "delete_selected", args)
        self.assertEqual(len(logs.output), 1)
        self.assertTrue(logs.output[0].endswith("reason=rotation_limit"))
        self.assertEqual(result["affected"], 1)
        self.assertEqual(result["references"], [])
        self.assertNotIn("delta", result)

    def test_rotation_category_delta_contains_only_created_folder_and_reconciles_plain_receipt(
        self,
    ):
        args = dict(identity=str(uuid4()), name="New folder", parent=ROOT_ID)
        prepared, generation = self.prepare("alice", "rotation_add_category", args)
        collection = self.request("alice", "policy")["collection"]
        request = dict(
            command="rotation_add_category",
            arguments=args,
            generation=generation,
            collection=collection,
            token=prepared["token"],
            confirmed=False,
            delta=1,
        )
        database = self.repository.database
        with patch.object(database, "_connect", wraps=database._connect) as opened:
            result = self.request("alice", "execute", **request)
        opened.assert_called_once_with(readonly=False)
        self.assertEqual(result["affected"], 1)
        self.assertEqual(result["references"], [])
        delta = result["delta"]
        self.assertEqual(delta["base_generation"], generation)
        self.assertEqual(delta["generation"], result["generation"])
        self.assertEqual(delta["entries"], [])
        self.assertIsNone(delta["category_order"])
        self.assertEqual(
            delta["rotation_category"],
            dict(id=args["identity"], name=args["name"], parent=ROOT_ID, revision="1"),
        )
        receipt = {key: value for key, value in result.items() if key != "delta"}
        self.assertEqual(self.request("alice", "reconcile", token=request["token"]), receipt)
        self.assertEqual(self.request("alice", "execute", **request), receipt)

    def test_browse_batch_is_ordered_bounded_and_generation_bound(self):
        board = self.create()
        first = self.save("alice", board, name="First")
        second = self.save("alice", board, name="Second")
        identities = [second["id"], first["id"]]
        generation = self.generation()
        result = self.query(
            "alice", "rotation_get_batch", identities=identities, generation=generation
        )
        self.assertEqual(result, {"generation": generation, "entries": [second, first]})
        with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
            self.query(
                "alice", "rotation_get_batch", identities=[first["id"]] * 2, generation=generation
            )
        self.create(name="New generation")
        self.assertEqual(
            self.query("alice", "rotation_get_batch", identities=identities, generation=generation)[
                "entries"
            ],
            [],
        )

    def test_browse_batch_accepts_a_complete_twenty_rotation_page(self):
        board = self.create()
        rotations = [self.save("alice", board, name=f"Page {index}") for index in range(20)]
        identities = [row["id"] for row in reversed(rotations)]
        generation = self.generation()
        result = self.query(
            "alice", "rotation_get_batch", identities=identities, generation=generation
        )
        self.assertEqual(result, {"generation": generation, "entries": list(reversed(rotations))})
        with self.assertRaisesRegex(LibraryError, "invalid_library_request"):
            self.query(
                "alice",
                "rotation_get_batch",
                identities=[*identities, str(uuid4())],
                generation=generation,
            )

    def test_move_checks_return_only_ordered_current_metadata(self):
        board = self.create()
        first = self.save("alice", board, name="First move check")
        second = self.save("alice", board, name="Second move check")
        identities = [second["id"], first["id"]]
        generation = self.generation()
        fields = ("id", "category_id", "revision", "trashed", "can_edit")
        self.assertEqual(
            self.query(
                "alice", "rotation_metadata_batch", identities=identities, generation=generation
            ),
            {
                "generation": generation,
                "entries": [{field: row[field] for field in fields} for row in (second, first)],
            },
        )
        self.assertEqual(
            self.query(
                "alice", "rotation_metadata_batch", identities=identities[:1], generation=generation
            )["entries"],
            [{field: second[field] for field in fields}],
        )
        with self.assertRaisesRegex(LibraryError, "unknown_rotation"):
            self.query(
                "alice",
                "rotation_metadata_batch",
                identities=[first["id"], str(uuid4())],
                generation=generation,
            )
        self.create(name="Changed during preflight")
        self.assertEqual(
            self.query(
                "alice", "rotation_metadata_batch", identities=identities, generation=generation
            ),
            {"generation": self.generation(), "entries": []},
        )

    def test_peer_rotation_delta_projects_metadata_and_falls_back_for_private_save(self):
        board = self.create()
        base = self.generation()
        value = self.save("alice", board)

        def peer_delta():
            policy = self.request("bob", "policy")
            return self.query(
                "bob",
                "library_peer_delta",
                generation=policy["generation"],
                base_generation=base,
                policy_revision=policy["policy_revision"],
            )["delta"]

        delta = peer_delta()
        self.assertEqual(delta["entries"], [])
        self.assertEqual(
            delta["rotations"], [self.query("bob", "rotation_metadata", identity=value["id"])]
        )
        self.execute(
            "alice",
            "rotation_save",
            dict(
                identity=str(uuid4()),
                revision="0",
                name="Private rotation",
                category_id=ROOT_ID,
                definition=self.definition(board),
                private=True,
            ),
        )
        self.assertIsNone(peer_delta())

    def test_rotation_save_delta_includes_active_and_recovery_copy(self):
        board = self.create()
        other = self.create("alice", "Other source")
        args = dict(
            identity=str(uuid4()),
            revision="0",
            name="Delta rotation",
            category_id=ROOT_ID,
            definition=self.definition(board, board),
        )
        replacement = self.definition(other, other)
        for revision, definition, count in (
            ("0", args["definition"], 1),
            ("1", replacement, 2),
            ("2", replacement, 1),
        ):
            args.update(revision=revision, definition=definition)
            prepared, generation = self.prepare("alice", "rotation_save", args)
            result = self.request(
                "alice",
                "execute",
                command="rotation_save",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=True,
                delta=1,
            )
            rows = result["delta"]["rotations"]
            self.assertEqual(result["delta"]["entries"], [])
            self.assertEqual(len(rows), count)
            self.assertEqual(result["references"], [[row["id"], row["revision"]] for row in rows])
            self.assertEqual(rows[0]["id"], args["identity"])
            self.assertEqual([row["trashed"] for row in rows], [False, True][:count])
            self.assertIs(
                result["delta"].get("definition_unchanged"), True if revision == "2" else None
            )

    def test_native_deleted_recovery_flags_preserve_edit_denial_and_match_execution(self):
        value = self.save("alice", self.create())
        self.execute("alice", "rotation_delete", self.item_arguments(value))
        native = self.query("controller", "rotation_get", identity=value["id"])
        self.assertFalse(native["can_edit"])
        self.assertFalse(native["available"])
        self.assertTrue(native["can_restore"])
        self.assertTrue(native["can_purge"])
        summary = self.query("controller", "rotation_metadata", identity=value["id"])
        self.assertEqual(summary["can_restore"], native["can_restore"])
        self.assertEqual(summary["can_purge"], native["can_purge"])
        page = self.query(
            "controller",
            "rotation_items",
            trashed=True,
            tags=[],
            match_all=False,
            limit=100,
            cursor=None,
        )
        self.assertTrue(page["entries"][0]["can_restore"])
        portable = self.query("alice", "rotation_get", identity=value["id"])
        self.assertNotIn("can_restore", portable)
        self.assertNotIn("can_purge", portable)
        self.execute("controller", "rotation_restore", self.item_arguments(native))
        restored = self.query("controller", "rotation_get", identity=value["id"])
        self.assertFalse(restored["can_restore"])
        self.assertFalse(restored["can_purge"])
        self.execute("controller", "rotation_delete", self.item_arguments(restored))
        deleted = self.query("controller", "rotation_get", identity=value["id"])
        self.execute("controller", "rotation_purge", self.item_arguments(deleted))
        with self.assertRaisesRegex(LibraryError, "unknown_rotation"):
            self.query("controller", "rotation_get", identity=value["id"])

    def test_content_replacement_keeps_one_recovery_copy_on_original_replay(self):
        first, second = self.create(name="First source"), self.create(name="Second source")
        value = self.save("alice", first, tags=["Keep"])
        args = dict(
            identity=value["id"],
            revision=value["revision"],
            name=value["name"],
            category_id=ROOT_ID,
            definition=self.definition(second, second),
        )
        prepared, generation = self.prepare("alice", "rotation_save", args)
        request = dict(
            command="rotation_save",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        committed = self.request("alice", "execute", **request)
        self.assertEqual(self.request("alice", "execute", **request), committed)
        deleted = self.query(
            "alice", "rotation_items", trashed=True, tags=[], match_all=True, limit=100, cursor=None
        )["entries"]
        self.assertEqual(len(deleted), 1)
        archived = self.query("alice", "rotation_get", identity=deleted[0]["id"])
        self.assertNotEqual(archived["id"], value["id"])
        self.assertEqual(archived["definition"], value["definition"])
        self.assertEqual(archived["tags"], ["Keep"])
        self.assertTrue(archived["trashed"])
        active = self.query("alice", "rotation_get", identity=value["id"])
        self.assertEqual(active["definition"], args["definition"])
        self.repository.validate_startup()

    def test_color_field_save_is_refused_for_every_role_without_changing_existing_content(self):
        from custom_components.vestahome.domain.connected_access import COLOR_FIELD

        definition = rotation_json.to_data(
            BoardRotation(
                tuple(
                    RotationEntry(uuid4(), UUID(COLOR_FIELD), LogicalMessage.blank())
                    for _ in range(2)
                )
            )
        )
        valid = self.save("alice", self.create(), tags=["Keep"])
        for actor in ("alice", "owner", "admin", "controller"):
            args = dict(
                identity=str(uuid4()),
                revision="0",
                name="Forbidden",
                category_id=ROOT_ID,
                definition=definition,
            )
            with (
                self.subTest(actor=actor),
                self.assertRaisesRegex(LibraryError, "unavailable_rotation_source"),
            ):
                self.prepare(actor, "rotation_save", args)
        args = dict(
            identity=valid["id"],
            revision=valid["revision"],
            name=valid["name"],
            category_id=ROOT_ID,
            definition=definition,
        )
        with self.assertRaisesRegex(LibraryError, "unavailable_rotation_source"):
            self.prepare("alice", "rotation_save", args)
        self.assertEqual(self.query("alice", "rotation_get", identity=valid["id"]), valid)

    def test_retained_color_field_metadata_is_readable_but_never_available(self):
        from custom_components.vestahome import rotation_records
        from custom_components.vestahome.domain.connected_access import COLOR_FIELD
        from custom_components.vestahome.domain.hashtags import HashtagSet
        from custom_components.vestahome.domain.saved_rotation import SavedRotation

        access = self.authority.capture(self.actors["alice"])
        value = SavedRotation(
            str(uuid4()),
            "Retained",
            BoardRotation(
                tuple(
                    RotationEntry(uuid4(), UUID(COLOR_FIELD), LogicalMessage.blank())
                    for _ in range(2)
                )
            ),
            owner_group=access.principal.group,
            revision=1,
            tags=HashtagSet(["Keep"]),
        )

        def restore(catalog):
            # Trusted recovery storage deliberately accepts the retained payload.
            rotation_records.write(catalog.records, value, creator="alice", lineage=value.id)
            catalog.records.changed = True

        self.repository._transaction(restore, write=True, access=access, before_commit=access.check)
        point = self.query("alice", "rotation_get", identity=value.id)
        summary = self.query("alice", "rotation_metadata", identity=value.id)
        self.assertFalse(point["available"])
        self.assertFalse(summary["available"])
        self.assertEqual(point["tags"], ["Keep"])
        self.assertEqual(point["definition"], rotation_json.to_data(value.definition))

        def source_plan(catalog):
            from custom_components.vestahome.rotation_metadata import COLUMNS

            return catalog.connection.execute(
                "EXPLAIN QUERY PLAN SELECT " + COLUMNS + " FROM rotations r WHERE r.id=?",
                (value.id,),
            ).fetchall()

        plan = self.repository._transaction(source_plan, access=access)
        self.assertTrue(any("rotation_source_lookup" in row[3] for row in plan))
        self.repository.validate_startup()

    def test_new_save_rejects_one_occurrence_without_creating_a_definition(self):
        board = self.create()
        definition = self.definition(board)
        definition["entries"] = definition["entries"][:1]
        args = dict(
            identity=str(uuid4()),
            revision="0",
            name="One",
            category_id=ROOT_ID,
            definition=definition,
        )
        with self.assertRaisesRegex(LibraryError, "empty_rotation"):
            self.prepare("alice", "rotation_save", args)
        self.assertEqual(
            self.query("alice", "rotation_items", tags=[], match_all=True, limit=10, cursor=None)[
                "entries"
            ],
            [],
        )

    def test_metadata_summaries_match_full_read_without_decoding_messages(self):
        board = self.create()
        saved = self.save("alice", board, tags=["Summary"])
        expected = self.query("alice", "rotation_get", identity=saved["id"])
        expected.pop("definition")
        with patch.object(
            LogicalMessage, "from_json", side_effect=AssertionError("Summary decoded content")
        ):
            self.assertEqual(
                self.query("alice", "rotation_metadata", identity=saved["id"]), expected
            )
            page = self.query(
                "alice", "rotation_items", tags=["summary"], match_all=True, limit=10, cursor=None
            )
            self.assertEqual(page["entries"], [expected])

    def test_bundled_shadowing_is_not_source_deletion_but_explicit_hide_removes_membership(self):
        from tests.test_connected_library import CANDLE

        original = self.request("alice", "get", identity=CANDLE)
        value = self.save("alice", original, tags=["Keep"])
        review = self.request("owner", "review_original", identity=CANDLE)
        self.execute(
            "owner", "replace_original", dict(review=review, message=self.message), confirmed=True
        )
        value = self.query("alice", "rotation_get", identity=value["id"])
        self.assertTrue(value["available"])
        self.execute(
            "alice",
            "rotation_save",
            dict(
                identity=value["id"],
                revision=value["revision"],
                name=value["name"],
                category_id=ROOT_ID,
                definition=value["definition"],
            ),
        )
        # A genuinely removed bundled source is independent from a saved shadow.
        second = "b34fa6e0-4d76-4fcb-9f82-51dad74b0003"
        public = self.request("alice", "get", identity=second)
        removed = self.save("alice", public, tags=["Retained"], name="Deleted source")
        current = self.request("owner", "get", identity=second)
        self.execute(
            "owner",
            "hide_original",
            dict(identity=second, revision=current["revision"], generation=self.generation()),
            confirmed=True,
        )
        after = self.query("alice", "rotation_get", identity=removed["id"])
        self.assertFalse(after["available"])
        self.assertEqual(after["tags"], ["Retained"])
        self.repository.validate_startup()

    def test_rotation_category_filter_and_cursor_are_exact_and_scoped(self):
        board = self.create()
        for name in ("One", "Two"):
            self.save("alice", board, name=name)
        request = dict(tags=[], match_all=True, limit=1, cursor=None, category_id=ROOT_ID)
        page = self.query("alice", "rotation_items", **request)
        self.assertIsNotNone(page["next"])
        with self.assertRaisesRegex(LibraryError, "stale_rotation_cursor"):
            self.query(
                "alice",
                "rotation_items",
                **(request | {"category_id": str(uuid4()), "cursor": page["next"]}),
            )
        self.assertEqual(
            self.query("alice", "rotation_items", **(request | {"category_id": str(uuid4())}))[
                "entries"
            ],
            [],
        )

    def test_rotation_category_lifecycle_rejects_cycles_and_preserves_trashed_definitions(self):
        parent, child = str(uuid4()), str(uuid4())
        self.execute(
            "alice", "rotation_add_category", dict(identity=parent, name="Parent", parent=ROOT_ID)
        )
        for actor in ("alice", "owner"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.prepare(
                    actor,
                    "rotation_update_category",
                    dict(identity=parent, name="Changed", parent=ROOT_ID, revision="1"),
                )
        with self.assertRaisesRegex(LibraryError, "invalid_category_tree"):
            self.prepare(
                "admin", "rotation_add_category", dict(identity=child, name="Child", parent=parent)
            )
        self.execute(
            "admin", "rotation_add_category", dict(identity=child, name="Child", parent=ROOT_ID)
        )
        generation = self.generation()
        with self.assertRaisesRegex(LibraryError, "invalid_category_tree"):
            self.prepare(
                "admin",
                "rotation_update_category",
                dict(identity=parent, name="Parent", parent=child, revision="1"),
            )
        self.assertEqual(self.generation(), generation)
        self.execute(
            "admin",
            "rotation_update_category",
            dict(identity=child, name="Renamed", parent=ROOT_ID, revision="1"),
        )
        value = self.save("admin", self.create("admin"), tags=["Keep"])
        self.execute(
            "admin",
            "rotation_save",
            dict(
                identity=value["id"],
                revision=value["revision"],
                name=value["name"],
                category_id=parent,
                definition=value["definition"],
            ),
        )
        value = self.query("admin", "rotation_get", identity=value["id"])
        self.execute("admin", "rotation_delete", self.item_arguments(value))
        self.execute(
            "admin", "rotation_delete_category", dict(identity=parent, revision="1"), confirmed=True
        )
        value = self.query("admin", "rotation_get", identity=value["id"])
        self.assertTrue(value["trashed"])
        self.assertEqual(value["category_id"], ROOT_ID)
        self.assertEqual(value["tags"], ["Keep"])
        categories = self.query("admin", "rotation_categories", limit=10, cursor=None)["entries"]
        self.assertEqual({entry["id"] for entry in categories}, {ROOT_ID, child})
        self.assertEqual(
            next(entry for entry in categories if entry["id"] == child)["parent"], ROOT_ID
        )
        with self.assertRaisesRegex(LibraryError, "protected_name"):
            self.prepare("admin", "rotation_delete_category", dict(identity=ROOT_ID, revision="1"))
        with self.assertRaisesRegex(LibraryError, "duplicate_category"):
            self.prepare(
                "admin",
                "rotation_add_category",
                dict(identity=str(uuid4()), name="RENAMED", parent=ROOT_ID),
            )
        self.assertEqual(
            self.request(
                "admin",
                "prepare",
                command="rotation_add_category",
                arguments=dict(identity=str(uuid4()), name="RENAMED", parent=ROOT_ID),
                generation=self.generation(),
                rejections=1,
            ),
            {"rejection": "duplicate_category"},
        )
        self.repository.validate_startup()

    def test_category_removal_cannot_modify_another_groups_private_rotation(self):
        category = str(uuid4())
        self.execute(
            "admin",
            "rotation_add_category",
            dict(identity=category, name="Shared folder", parent=ROOT_ID),
        )
        value = self.save("alice", self.create(private=True), tags=["Private"])
        self.execute(
            "alice",
            "rotation_save",
            dict(
                identity=value["id"],
                revision=value["revision"],
                name=value["name"],
                category_id=category,
                definition=value["definition"],
            ),
        )
        generation = self.generation()
        for actor, visible in (("alice", 1), ("admin", 0)):
            policy = self.request(actor, "policy")
            review = dict(
                category_id=category,
                generation=generation,
                policy_revision=policy["policy_revision"],
            )
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.query(actor, "rotation_category_review", **review)
            counts = self.query(actor, "rotation_category_counts", limit=32, cursor=None)
            self.assertEqual(
                next(row["active_count"] for row in counts["entries"] if row["id"] == category),
                visible,
            )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.query("admin", "rotation_category_review", **review, source=value["id"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("admin", "rotation_delete_category", dict(identity=category, revision="1"))
        self.assertEqual(self.generation(), generation)
        self.assertEqual(
            self.query("alice", "rotation_get", identity=value["id"])["category_id"], category
        )

    def test_trash_restore_collision_and_purge_preserve_originals_without_replaying(self):
        board = self.create()
        value = self.save("alice", board, board, tags=["Keep"], name="Reusable")
        arguments = self.item_arguments(value)
        prepared, generation = self.prepare("alice", "rotation_delete", arguments)
        outcome = self.request(
            "alice",
            "execute",
            command="rotation_delete",
            arguments=arguments,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        deleted = self.query("alice", "rotation_get", identity=value["id"])
        self.assertTrue(deleted["trashed"])
        self.assertFalse(deleted["available"])
        self.assertFalse(deleted["can_edit"])
        self.assertEqual(deleted["tags"], ["Keep"])
        self.assertEqual(deleted["definition"], value["definition"])
        for actor in ("bob", "owner"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.query(actor, "rotation_get", identity=value["id"])
            self.assertEqual(
                self.query(actor, "rotation_tags", trashed=True, limit=10, cursor=None)["entries"],
                [],
            )
        self.assertEqual(
            self.query("admin", "rotation_tags", trashed=True, limit=10, cursor=None)["entries"][0][
                "count"
            ],
            "1",
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.retag("alice", deleted, ["No"])
        self.save("alice", board, name="Reusable")
        self.execute("alice", "rotation_restore", self.item_arguments(deleted))
        restored = self.query("alice", "rotation_get", identity=value["id"])
        self.assertEqual(restored["name"], "Reusable (restored 1)")
        self.assertEqual(restored["tags"], ["Keep"])
        self.assertEqual(restored["definition"], value["definition"])
        self.assertTrue(restored["available"])
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), outcome)
        self.execute("alice", "rotation_delete", self.item_arguments(restored))
        deleted = self.query("alice", "rotation_get", identity=value["id"])
        self.execute("alice", "rotation_purge", self.item_arguments(deleted))
        with self.assertRaisesRegex(LibraryError, "unknown_rotation"):
            self.query("alice", "rotation_get", identity=value["id"])
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), outcome)
        self.repository.validate_startup()
        backup = self.directory / "lifecycle.sqlite3"
        self.repository.backup(backup)
        self.repository = ConnectedLibraryRepository(backup, self.text)
        self.repository.validate_startup()
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), outcome)

    def test_private_trash_and_lifecycle_cursors_do_not_leak_or_cross_scopes(self):
        board = self.create(private=True)
        values = [self.save("alice", board, tags=["Secret"], name=name) for name in ("One", "Two")]
        for value in values:
            self.execute("alice", "rotation_delete", self.item_arguments(value))
        query = dict(tags=[], match_all=True, trashed=True, limit=1, cursor=None)
        page = self.query("alice", "rotation_items", **query)
        self.assertIsNotNone(page["next"])
        with self.assertRaisesRegex(LibraryError, "stale_rotation_cursor"):
            self.query(
                "alice", "rotation_items", **(query | {"trashed": False, "cursor": page["next"]})
            )
        for actor in ("bob", "owner", "admin"):
            self.assertEqual(self.query(actor, "rotation_items", **query)["entries"], [])
            self.assertEqual(
                self.query(actor, "rotation_tags", trashed=True, limit=10, cursor=None)["entries"],
                [],
            )
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.query(actor, "rotation_get", identity=values[0]["id"])

    def test_definition_save_preserves_current_tags_and_explicit_tag_edit_clears(self):
        board = self.create()
        value = self.save("alice", board, tags=["Original"])
        self.retag("alice", value, ["Current"])
        current = self.query("alice", "rotation_get", identity=value["id"])
        self.execute(
            "alice",
            "rotation_save",
            dict(
                identity=current["id"],
                revision=current["revision"],
                name="Edited",
                category_id=ROOT_ID,
                definition=current["definition"],
                tags=[],
            ),
        )
        current = self.query("alice", "rotation_get", identity=value["id"])
        self.assertEqual(current["tags"], ["Current"])
        self.retag("alice", current, [])
        self.assertEqual(self.query("alice", "rotation_get", identity=value["id"])["tags"], [])

    def test_names_collide_only_within_the_same_rotation_ownership_namespace(self):
        board = self.create()
        first = self.save("alice", board, name="Café")
        generation = self.generation()
        with self.assertRaisesRegex(LibraryError, "duplicate_name"):
            self.save("alice", board, name="CAFÉ")
        self.assertEqual(
            self.request(
                "alice",
                "prepare",
                command="rotation_save",
                arguments=dict(
                    identity=str(uuid4()),
                    revision="0",
                    name="CAFÉ",
                    category_id=ROOT_ID,
                    definition=self.definition(board, board),
                ),
                generation=generation,
                rejections=1,
            ),
            {"rejection": "duplicate_name"},
        )
        self.assertEqual(self.generation(), generation)
        peer = self.save("bob", board, name="CAFÉ")
        self.assertNotEqual(peer["id"], first["id"])
        self.assertEqual(self.query("alice", "rotation_get", identity=first["id"])["name"], "Café")
        self.repository.validate_startup()

    def query(self, actor, op, **values):
        return self.request(
            actor, op, collection=self.request(actor, "policy")["collection"], **values
        )

    def definition(self, *boards):
        if len(boards) == 1:
            boards = (*boards, *boards)
        return rotation_json.to_data(
            BoardRotation(
                tuple(
                    RotationEntry(
                        uuid4(),
                        UUID(board["id"]),
                        LogicalMessage.from_json(json.dumps(board["message"])),
                        RotationTransition("row", 75, 2) if index == 0 else None,
                    )
                    for index, board in enumerate(boards)
                ),
                RotationTiming(2, 10),
            )
        )

    def save(self, actor, *boards, tags=None, name="Synthetic rotation"):
        if len(boards) == 1:
            boards = (*boards, *boards)
        identity = str(uuid4())
        args = dict(
            identity=identity,
            revision="0",
            name=name,
            category_id=ROOT_ID,
            definition=self.definition(*boards),
        )
        if tags is not None:
            args["tags"] = tags
        self.execute(actor, "rotation_save", args)
        return self.query(actor, "rotation_get", identity=identity)

    def retag(self, actor, value, tags, *, confirmed=False):
        return self.execute(
            actor,
            "rotation_set_tags",
            dict(identity=value["id"], revision=value["revision"], tags=tags),
            confirmed=confirmed,
        )

    def test_saved_rotation_preserves_occurrence_order_transitions_and_independent_tags(self):
        board = self.create()
        rotation = self.save("alice", board, board, tags=["RotationOnly", "Straße"])
        self.assertEqual(
            [entry["board"] for entry in rotation["definition"]["entries"]],
            [board["id"], board["id"]],
        )
        self.assertEqual(rotation["definition"]["entries"][0]["transition"]["strategy"], "row")
        self.assertIsNone(rotation["definition"]["entries"][1]["transition"])
        metadata = self.query("alice", "rotation_metadata", identity=rotation["id"])
        self.assertNotIn("definition", metadata)
        self.assertEqual(metadata["tags"], ["RotationOnly", "Straße"])
        self.repository.validate_startup()
        backup = self.directory / "rotation-backup.sqlite3"
        self.repository.backup(backup)
        self.repository = ConnectedLibraryRepository(backup, self.text)
        self.repository.validate_startup()
        self.assertEqual(self.query("alice", "rotation_get", identity=rotation["id"]), rotation)

    def test_private_sources_and_tag_edit_roles_reuse_content_permissions(self):
        public = self.create("alice")
        private = self.create("alice", "Secret", private=True)
        rotation = self.save("alice", public, tags=["Public"])
        private_rotation = self.save("alice", private, name="Private rotation")
        self.assertTrue(private_rotation["private"])
        for actor in ("bob", "owner", "admin"):
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.save(actor, private)
            with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
                self.query(actor, "rotation_get", identity=private_rotation["id"])
        self.execute(
            "controller",
            "rotation_save",
            dict(
                identity=private_rotation["id"],
                revision=private_rotation["revision"],
                name="Reviewed private rotation",
                category_id=ROOT_ID,
                definition=private_rotation["definition"],
            ),
            confirmed=True,
        )
        reviewed = self.query("controller", "rotation_get", identity=private_rotation["id"])
        self.assertEqual(reviewed["name"], "Reviewed private rotation")
        self.assertEqual(reviewed["ownership"], private_rotation["ownership"])
        self.assertFalse(reviewed["available"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.retag("bob", rotation, ["No"])
        owner_detail = self.query("owner", "rotation_get", identity=rotation["id"])
        owner_summary = self.query("owner", "rotation_metadata", identity=rotation["id"])
        self.assertTrue(owner_summary["can_edit"])
        self.assertEqual(owner_detail["can_edit"], owner_summary["can_edit"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("owner", "rotation_delete", self.item_arguments(rotation))
        args = dict(identity=rotation["id"], revision=rotation["revision"], tags=["Owner"])
        prepared, generation = self.prepare("owner", "rotation_set_tags", args)
        self.assertTrue(prepared["confirmation_required"])
        with self.assertRaisesRegex(LibraryError, "connected_confirmation_required"):
            self.request(
                "owner",
                "execute",
                command="rotation_set_tags",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
            )
        self.request(
            "owner",
            "execute",
            command="rotation_set_tags",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=True,
        )
        current = self.query("admin", "rotation_get", identity=rotation["id"])
        self.retag("admin", current, ["Admin"], confirmed=True)
        self.assertEqual(
            self.query("alice", "rotation_get", identity=rotation["id"])["tags"], ["Admin"]
        )

    def test_owner_cannot_put_its_private_source_into_another_groups_rotation(self):
        public = self.create("alice")
        rotation = self.save("alice", public)
        private = self.create("owner", "Owner private", private=True)
        args = dict(
            identity=rotation["id"],
            revision=rotation["revision"],
            name=rotation["name"],
            category_id=ROOT_ID,
            definition=self.definition(private),
        )
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.prepare("owner", "rotation_save", args)

    def test_source_delete_removes_every_occurrence_without_dropping_tags_or_private_floor(self):
        board = self.create(private=True)
        rotation = self.save("alice", board, board, tags=["Keep"])
        self.execute("alice", "delete", self.item_arguments(board))
        empty = self.query("alice", "rotation_get", identity=rotation["id"])
        self.assertFalse(empty["available"])
        self.assertEqual(empty["definition"]["entries"], [])
        self.assertTrue(empty["private"])
        self.assertEqual(empty["tags"], ["Keep"])
        args = dict(
            identity=empty["id"],
            revision=empty["revision"],
            name=empty["name"],
            category_id=ROOT_ID,
            definition=empty["definition"],
        )
        with self.assertRaisesRegex(LibraryError, "empty_rotation"):
            self.prepare("alice", "rotation_save", args)
        self.repository.validate_startup()

    def test_private_tightening_updates_own_rotation_and_removes_foreign_membership_atomically(
        self,
    ):
        board = self.create()
        own = self.save("alice", board, tags=["Own"])
        peer = self.save("bob", board, tags=["Peer"])
        self.execute("alice", "set_privacy", self.item_arguments(board) | {"private": True})
        self.assertTrue(self.query("alice", "rotation_get", identity=own["id"])["private"])
        self.assertFalse(self.query("bob", "rotation_get", identity=peer["id"])["available"])
        with self.assertRaisesRegex(LibraryError, "connected_unauthorized"):
            self.query("bob", "rotation_get", identity=own["id"])
        self.repository.validate_startup()

    def test_exact_tag_queries_hide_private_tags_and_bind_cursors(self):
        board = self.create()
        first = self.save("alice", board, tags=["red", "green"], name="First")
        second = self.save("alice", board, tags=["red"], name="Second")
        self.save(
            "alice", self.create("alice", "Secret", private=True), tags=["hidden"], name="Hidden"
        )
        query = dict(tags=["RED"], match_all=True, limit=1, cursor=None)
        page = self.query("alice", "rotation_items", **query)
        next_page = self.query("alice", "rotation_items", **(query | {"cursor": page["next"]}))
        self.assertEqual(
            {page["entries"][0]["id"], next_page["entries"][0]["id"]}, {first["id"], second["id"]}
        )
        with self.assertRaisesRegex(LibraryError, "stale_rotation_cursor"):
            self.query("bob", "rotation_items", **(query | {"cursor": page["next"]}))
        counts = self.query("bob", "rotation_tags", limit=20, cursor=None)
        self.assertEqual(
            {value["key"]: value["count"] for value in counts["entries"]},
            {"green": "1", "red": "2"},
        )

    def test_original_replay_after_retag_returns_old_outcome_without_reapplying_metadata(self):
        board = self.create()
        identity = str(uuid4())
        args = dict(
            identity=identity,
            revision="0",
            name="Original",
            category_id=ROOT_ID,
            definition=self.definition(board),
            tags=["First"],
        )
        prepared, generation = self.prepare("alice", "rotation_save", args)
        original = self.request(
            "alice",
            "execute",
            command="rotation_save",
            arguments=args,
            generation=generation,
            token=prepared["token"],
            confirmed=False,
        )
        value = self.query("alice", "rotation_get", identity=identity)
        self.retag("alice", value, ["Later"])
        self.assertEqual(self.request("alice", "reconcile", token=prepared["token"]), original)
        self.assertEqual(
            self.request(
                "alice",
                "execute",
                command="rotation_save",
                arguments=args,
                generation=generation,
                token=prepared["token"],
                confirmed=False,
            ),
            original,
        )
        self.assertEqual(self.query("alice", "rotation_get", identity=identity)["tags"], ["Later"])
        self.repository.validate_startup()
