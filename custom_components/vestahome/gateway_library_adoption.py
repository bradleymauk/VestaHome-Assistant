"""Opt-in atomic saved-copy adoption and non-executing original-outcome lookup."""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime

from . import library_adoption_receipts as receipts
from .domain.library import LibraryCategory, LibraryError, LibraryItem
from .domain.library_names import comparison_key, mutable_board_identity, saved_board_name
from .domain.message import LogicalMessage
from .gateway_approvals import ApprovalError
from .gateway_library_adoption_wire import AdoptionEnvelope, _document, _request
from .gateway_library_mutations import validate_context
from .gateway_snapshot_stamp import decode
from .library_catalog_repository import CatalogRepository
from .library_database import _off_loop
from .library_installation import InstallationRepository
from .library_receipts import OperationToken


@dataclass(frozen=True, slots=True, repr=False)
class AdoptionResult:
    """Complete original receipt; attribution references contain only new records."""

    payload: bytes
    references: tuple


def inspect(envelope):
    if type(envelope) is not AdoptionEnvelope:
        raise LibraryError("invalid_library_adoption")
    value = _document(envelope.encode())
    _request(value)
    stamp = decode(json.dumps(value["proposal"]["stamp"]).encode())
    token = value["token"]
    if token is not None:
        token = OperationToken(token["collection"], int(token["sequence"]), token["nonce"])
    return value, stamp, token


def validate_inputs(identity, binding, envelope, fence):
    value, stamp, token = inspect(envelope)
    validate_context(identity, binding, stamp, value["phase"], token, fence)


def _fingerprint(identity, binding, proposal):
    context = [identity.origin, identity.coordinator, identity.history, identity.revision, *binding]
    return hashlib.sha256(
        b"gateway-library-adoption-v1\0"
        + json.dumps([context, proposal], sort_keys=True, separators=(",", ":")).encode()
    ).digest()


def _check_catalog(catalog, proposal):
    _, identity, revision, digest = catalog.connection.execute(
        "SELECT * FROM catalog_state"
    ).fetchone()
    if proposal["catalog"] != {"id": identity, "revision": str(revision), "sha256": digest.hex()}:
        raise LibraryError("stale_library_snapshot")


def _check_creations(catalog, proposal):
    records = catalog.records
    reserved = {asset.identity for asset in catalog.catalog.assets}
    reserved_names = {comparison_key(asset.name) for asset in catalog.catalog.assets}
    categories = {entry["id"] for entry in proposal["categories"]}
    for field in ("categories", "boards"):
        for entry in proposal[field]:
            if field == "boards":
                mutable_board_identity(entry["id"])
                saved_board_name(entry["name"])
            if entry["id"] in reserved or records.identity_exists(entry["id"]):
                raise LibraryError("identity_collision")
            key = comparison_key(entry["name"])
            if records.name_exists(key, category=field == "categories") or (
                field == "boards" and key in reserved_names
            ):
                raise LibraryError("duplicate_name")
    for board in proposal["boards"]:
        if board["category"] not in categories:
            target = records.category(board["category"])
            if target.revision != int(board["category_revision"]):
                raise LibraryError("stale_revision")


def _ranks(catalog, proposal):
    """Reserve lower descending ranks without rewriting any existing member."""
    result, connection = {}, catalog.connection
    counts = {}
    for board in proposal["boards"]:
        counts[board["category"]] = counts.get(board["category"], 0) + 1
    next_order = connection.execute("SELECT next_order FROM collection").fetchone()[0]
    for category, count in counts.items():
        lowest = connection.execute(
            "SELECT min(rank) FROM (SELECT rank FROM items WHERE category_id=? AND trashed=0 "
            "UNION ALL SELECT rank FROM catalog_overlays WHERE category_id=? AND hidden=0)",
            (category, category),
        ).fetchone()[0]
        if lowest is None:
            if next_order > 2**63 - 1 - count:
                raise LibraryError("order_exhausted")
            next_order += count
            lowest = next_order + 1
        if lowest <= count:
            raise LibraryError("order_exhausted")
        result[category] = lowest - 1
    return result, next_order


def _apply(catalog, proposal, now):
    _check_creations(catalog, proposal)
    ranks, next_order = _ranks(catalog, proposal)
    connection, records = catalog.connection, catalog.records
    position = connection.execute("SELECT category_count FROM collection").fetchone()[0]
    if position > 2**63 - 1 - len(proposal["categories"]):
        raise LibraryError("order_exhausted")
    for category in proposal["categories"]:
        records.activate_category(LibraryCategory(category["id"], category["name"]))
    connection.execute("UPDATE collection SET next_order=?", (next_order,))
    for board in proposal["boards"]:
        captured = (
            datetime.fromisoformat(board["captured"])
            .astimezone(UTC)
            .isoformat()
            .replace("+00:00", "Z")
        )
        records.write_item(
            LibraryItem(
                board["id"],
                board["name"],
                board["category"],
                LogicalMessage.from_json(json.dumps(board["message"])),
                captured,
                ranks[board["category"]],
            )
        )
        ranks[board["category"]] -= 1
    records.changed = True
    committed = now()
    if not isinstance(committed, datetime) or committed.tzinfo is None:
        raise LibraryError("invalid_clock")
    result = {
        "generation": str(records.generation + 1),
        "committed": committed.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        **{
            field: [{"id": entry["id"], "revision": "1"} for entry in proposal[field]]
            for field in ("categories", "boards")
        },
    }
    return AdoptionResult(
        json.dumps(result, separators=(",", ":")).encode(),
        tuple((entry["id"], 1) for field in ("categories", "boards") for entry in proposal[field]),
    )


def adopt(repository, store, identity, binding, envelope, fence):
    """One worker transaction; no provider operation, retry or implicit store creation."""
    _off_loop()
    validate_inputs(identity, binding, envelope, fence)
    if type(store) is not receipts.AdoptionReceiptStore:
        raise LibraryError("unsupported_library_adoption")
    if type(repository) is InstallationRepository:
        repository = repository.repository
    if type(repository) is not CatalogRepository:
        raise LibraryError("unsupported_library_adoption")
    value, stamp, token = inspect(envelope)
    proposal, phase = value["proposal"], value["phase"]
    fingerprint = _fingerprint(identity, binding, proposal)

    def operation(catalog):
        collection = catalog.connection.execute("SELECT collection_id FROM collection").fetchone()[
            0
        ]
        if collection != stamp.collection:
            raise LibraryError("stale_library_snapshot")
        receipts.check_scope(catalog.connection, collection, catalog.records.generation)
        _check_catalog(catalog, proposal)
        if phase != "prepare":
            payload = receipts.lookup(catalog.connection, token, fingerprint)
            if payload is not None:
                return AdoptionResult(payload, ())
            if phase == "reconcile":
                return None
        if catalog.records.generation != stamp.generation or stamp.generation == 2**63 - 1:
            raise LibraryError("stale_library_snapshot")
        if phase == "prepare":
            _check_creations(catalog, proposal)
            _ranks(catalog, proposal)
            return receipts.reserve(catalog.connection, collection, fingerprint)
        result = _apply(catalog, proposal, repository.now)
        receipts.commit(catalog.connection, token, result.payload, stamp.generation + 1)
        return result

    try:
        with store.participating():
            return repository._transaction(
                operation,
                write=phase != "reconcile",
                before_commit=None if fence is None else fence.claim,
            )
    except ApprovalError:
        raise LibraryError("gateway_unauthorized") from None
