"""Bound-client display metadata; never a compatibility or authorization grant."""

import re

from .gateway_approvals import ApprovalError


def version(value):
    if (
        type(value) is not str
        or re.fullmatch(
            r"[0-9]{1,5}(?:\.[0-9]{1,5}){1,3}(?:[-+][A-Za-z0-9][A-Za-z0-9.+-]{0,47})?", value
        )
        is None
    ):
        raise ApprovalError()
    return value


def validate_versions(value):
    versions = value.get("client_versions", {})
    if type(versions) is not dict or len(versions) > 256:
        raise ApprovalError()
    for client, reported in versions.items():
        if client not in value["computers"]:
            raise ApprovalError()
        version(reported)


def report(store, access, reported, before_commit):
    reported = version(reported)
    access.check()
    if access.actor.controller:
        raise ApprovalError()
    current = store.read()
    client = access.actor.client
    if current.get("client_versions", {}).get(client) != reported:

        def change(value):
            value.setdefault("client_versions", {})[client] = reported

        def commit():
            access.check()
            before_commit()

        current = store.change_presentation(current["revision"], change, commit)
    return dict(app_version=reported, policy_revision=str(current["revision"]))
