"""Test-only paired Board and Rotation moves through the connected Library."""

import json
from types import SimpleNamespace
from uuid import UUID, uuid4

from custom_components.vestahome.domain import rotation_json
from custom_components.vestahome.domain._library_names import SAVED_CATEGORY_ID
from custom_components.vestahome.domain.message import LogicalMessage
from custom_components.vestahome.domain.rotations import BoardRotation, RotationEntry
from custom_components.vestahome.domain.saved_rotation import ROOT_ID

COUNT = 73
BOARDS = "boards"
ROTATIONS = "rotations"


async def command(peer, value):
    if set(value) != {"op", "kind"} or value["kind"] not in (BOARDS, ROTATIONS):
        raise ValueError("invalid_fixture_bulk_request")
    kind = value["kind"]
    if value["op"] == "bulk-move-seed":
        return await seed(peer, kind)
    return await move_as_browser(peer, kind)


async def seed(peer, kind):
    if hasattr(peer, "bulk_move") or peer.peer_library_write is None:
        raise ValueError("fixture_bulk_already_seeded")
    execute = peer.fixture.execute

    def write(operation, **fields):
        return peer.peer_library_write("client-a", operation, fields)

    def create_category(name):
        if kind == BOARDS:
            return write("add_category", name=name)["references"][0][0]
        identity = str(uuid4())
        write("rotation_add_category", identity=identity, name=name, parent=ROOT_ID)
        return identity

    source = await execute(lambda: create_category("Interop bulk source"))
    destination = await execute(lambda: create_category("Interop bulk destination"))
    frame = LogicalMessage.blank()

    def create_board(category, name):
        return write("create", name=name, category_id=category, message=frame.to_data())[
            "references"
        ][0][0]

    if kind == ROTATIONS:
        source_board = await execute(lambda: create_board(SAVED_CATEGORY_ID, "Interop source"))
        definition = rotation_json.to_data(
            BoardRotation(
                tuple(RotationEntry(uuid4(), UUID(source_board), frame) for _ in range(2))
            )
        )

    def create(index):
        name = f"Interop bulk {index:03d}"
        if kind == BOARDS:
            return create_board(source, name)
        identity = str(uuid4())
        write(
            "rotation_save",
            identity=identity,
            revision="0",
            name=name,
            category_id=source,
            definition=definition,
            tags=[],
            private=False,
        )
        return identity

    identities = [await execute(lambda index=index: create(index)) for index in range(COUNT)]
    peer.bulk_move = (kind, source, destination, identities)
    return {"source": source, "destination": destination, "ids": identities}


async def move_as_browser(peer, kind):
    actual_kind, source, destination, identities = peer.bulk_move
    if kind != actual_kind:
        raise ValueError("fixture_wrong_bulk_kind")
    get, move = ("get", "move") if kind == BOARDS else ("rotation_get", "rotation_move")

    def change(identity):
        read = peer.peer_library_read
        policy = read("browser", "policy")
        fields = {"collection": policy["collection"]} if kind == ROTATIONS else {}
        row = read("browser", get, identity=identity, **fields)
        if row["category_id"] != destination:
            raise ValueError("fixture_browser_did_not_observe_windows_move")
        arguments = dict(identity=identity, revision=row["revision"], category_id=source)
        original = dict(
            collection=policy["collection"], generation=policy["generation"], nonce=str(uuid4())
        )
        result = read(
            "browser",
            "direct",
            **original,
            command=move,
            arguments=arguments,
            policy_revision=policy["policy_revision"],
            delta=1,
            rejections=2,
        )
        if result == dict(rejection="connected_confirmation_required", nonce=original["nonce"]):
            assert read("browser", "policy") == policy
            result = peer.peer_library_write("browser", move, arguments)
        else:
            assert result.pop("delta")["generation"] == result["generation"]
            assert read("browser", "reconcile_direct", **original) == result
        if not any(reference[0] == identity for reference in result["references"]):
            raise ValueError("fixture_bulk_unverified")
        return True

    receipts = [
        await peer.fixture.execute(lambda identity=identity: change(identity))
        for identity in identities
    ]
    return {"verified": len(receipts)}


async def move_note_as_browser(peer, request):
    """Verify the Windows result, then move the same Notes as the HA admin."""
    from custom_components.vestahome.connected_library_browser import request as browser_request

    if set(request) != {"op", "kind", "source", "destination", "ids"}:
        raise ValueError("invalid_fixture_bulk_request")
    kind, source, destination, identities = (
        request["kind"],
        request["source"],
        request["destination"],
        request["ids"],
    )
    if (
        kind not in (BOARDS, ROTATIONS)
        or type(identities) is not list
        or not 1 <= len(identities) <= COUNT
    ):
        raise ValueError("invalid_fixture_bulk_request")
    if (
        source == destination
        or len({UUID(value) for value in identities + [source, destination]}) != len(identities) + 2
    ):
        raise ValueError("invalid_fixture_bulk_identity")
    hass = peer.fixture.hass
    lease = SimpleNamespace(active=True)

    async def bind(_hass, _connection, owner, current):
        def check(candidate):
            assert candidate is owner and current(candidate)

        return SimpleNamespace(
            user_id="synthetic-restore-admin",
            token_id="synthetic-restore-token",
            check_owner=check,
            close=lambda: None,
        )

    async def send(op, **fields):
        product = {} if op == "policy" else {"product": "Note"}
        payload = json.dumps(dict(version=2, op=op, **product, **fields))
        result = await browser_request(
            hass, peer.fixture.connection, peer.library, payload, lease, bind=bind
        )
        return json.loads(result)["result"]

    async def change(identity):
        policy = await send("policy")
        get, move = ("get", "move") if kind == BOARDS else ("rotation_get", "rotation_move")
        extra = {"collection": policy["collection"]} if kind == ROTATIONS else {}
        row = await send(get, identity=identity, **extra)
        if row["category_id"] != source:
            raise AssertionError("The HA reader did not observe the expected Note membership.")
        fields = dict(
            command=move,
            generation=policy["generation"],
            collection=policy["collection"],
            arguments=dict(identity=identity, revision=row["revision"], category_id=destination),
        )
        nonce = str(uuid4())
        receipt = await send(
            "direct",
            **fields,
            nonce=nonce,
            policy_revision=policy["policy_revision"],
            delta=1,
            rejections=2,
        )
        if receipt == dict(rejection="connected_confirmation_required", nonce=nonce):
            assert await send("policy") == policy
            prepared = await send("prepare", **fields, policy_revision=policy["policy_revision"])
            assert prepared["confirmation_required"]
            token = prepared["token"]
            receipt = await send("execute", **fields, token=token, confirmed=True)
            assert await send("reconcile", token=token) == receipt
        else:
            assert receipt.pop("delta")["generation"] == receipt["generation"]
            assert (
                await send(
                    "reconcile_direct",
                    collection=fields["collection"],
                    generation=fields["generation"],
                    nonce=nonce,
                )
                == receipt
            )
        assert receipt["references"] == [[identity, str(int(row["revision"]) + 1)]]

    for identity in identities:
        await change(identity)
    return {"verified": len(identities)}
