"""Strict mixed lifecycle descriptors; the existing Templates admin gate owns I/O."""

import json

from .domain.library import LibraryError
from .library_installation import InstallationRepository
from .library_template_recovery import MixedRecovery
from .library_wire import committed, counter, fields, token


def dispatch(library, templates, request, *, attribution=None):
    """Prepare/execute/reconcile one exact bounded mixed request on the SQL worker."""
    fields(request, {"op", "arguments"}, {"token"})
    op = request["op"]
    if type(op) is not str or op not in ("mixed_prepare", "mixed_execute", "mixed_reconcile"):
        raise LibraryError("invalid_mixed_recovery")
    fields(request, {"op", "arguments"} | ({"token"} if op != "mixed_prepare" else set()))
    values = fields(
        request["arguments"],
        {
            "command",
            "board_ids",
            "generation",
            "store_id",
            "template_generation",
            "template_ids",
            "confirm",
        },
    )
    arguments = {
        **values,
        "generation": counter(values["generation"]),
        "template_generation": counter(values["template_generation"]),
    }
    if type(library) is InstallationRepository:
        library = library.repository
    owner = MixedRecovery(library, templates, attribution=attribution)
    if op == "mixed_prepare":
        reserved = owner.prepare(**arguments)
        result = {
            "collection_id": reserved.collection_id,
            "sequence": str(reserved.sequence),
            "nonce": reserved.nonce,
        }
    else:
        operation = owner.execute if op == "mixed_execute" else owner.reconcile
        result = committed(operation(token(request["token"]), **arguments))
    return json.dumps(result, separators=(",", ":"))
