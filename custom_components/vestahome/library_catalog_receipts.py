"""Explicit schema-five retry admission; no wire registration or private payload receipts."""

import hashlib
import inspect
import json
from dataclasses import fields

from . import library_receipts as receipts
from .domain.catalog_library import CatalogOverlay, CatalogReview
from .domain.catalog_mutations import CatalogMutations
from .domain.library import LibraryCategory, LibraryError, LibraryItem
from .domain.message import LogicalMessage

COMMANDS = {
    name: getattr(CatalogMutations, name)
    for name in (
        *receipts.COMMANDS,
        "replace_original",
        "hide_original",
        "move_original",
        "restore_original",
        "purge_original",
        "move_graphic_to_new_category",
    )
}


def request(command, args, kwargs):
    if command != "replace_original":
        arguments, fingerprint = receipts._request(command, args, kwargs, COMMANDS)
        return arguments, hashlib.sha256(b"catalog-v1\0" + fingerprint).digest()
    try:
        bound = inspect.signature(CatalogMutations.replace_original).bind(None, *args, **kwargs)
        review, message = bound.arguments["review"], bound.arguments["message"]
        if type(review) is not CatalogReview or not isinstance(message, LogicalMessage):
            raise ValueError()
        captured = {field.name: getattr(review, field.name) for field in fields(CatalogReview)}
        # Re-admit even a frozen object deliberately tampered with by a caller.
        CatalogReview(**captured)
        if any(
            value > 2**63 - 1
            for value in (
                review.catalog_revision,
                review.overlay_revision,
                review.generation,
                review.linked_revision or 0,
            )
        ):
            raise ValueError()
        captured["message"] = review.message.to_json()
        payload = json.dumps(
            ["catalog-v1", command, captured, message.to_json()], sort_keys=True, ensure_ascii=False
        ).encode("utf-8")
    except TypeError, ValueError, KeyError, UnicodeError:
        raise LibraryError("invalid_operation") from None
    if len(payload) > receipts.REQUEST_BYTES:
        raise LibraryError("operation_too_large")
    return {"review": review, "message": message}, hashlib.sha256(payload).digest()


def execute(catalog, token, command, arguments, fingerprint, *, new_id, now):
    records = catalog.records
    original, payload = receipts.lookup(records, token)
    if original != fingerprint:
        raise LibraryError("operation_mismatch")
    if payload is not None:
        return receipts.decode_result(payload)
    result = COMMANDS[command](CatalogMutations(catalog, new_id=new_id, now=now), **arguments)
    references = []
    for value in result if type(result) is tuple else (result,):
        if isinstance(value, (LibraryItem, LibraryCategory)):
            references.append((value.id, value.revision))
        elif type(value) is CatalogOverlay:
            references.append((value.original_id, value.revision))
    outcome = [
        records.generation + int(records.changed),
        references,
        result if type(result) is int else None,
    ]
    payload = json.dumps(outcome, separators=(",", ":"))
    decoded = receipts.decode_result(payload)
    records.connection.execute(
        "UPDATE receipts SET result=? WHERE sequence=?", (payload, token.sequence)
    )
    return decoded
