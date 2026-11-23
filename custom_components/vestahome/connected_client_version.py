"""Bound-client display metadata; never a compatibility or authorization grant."""

import re
import unicodedata

from .domain.library import LibraryError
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


def computer_label(value):
    if (
        type(value) is not str
        or not value
        or value.strip() != value
        or any(unicodedata.category(char).startswith("C") for char in value)
        or len(value.encode("utf-8")) > 128
    ):
        raise ApprovalError()
    return value


def report(store, access, reported, before_commit, label=None, client_platform=None):
    reported = version(reported)
    if label is not None:
        label = computer_label(label)
    access.check()
    if access.actor.controller:
        raise ApprovalError()
    current = store.read()
    client = access.actor.client
    platforms = None
    if client_platform is not None:
        from .connected_client_platform import ClientPlatformStore, platform

        client_platform = platform(client_platform)
        platform_store = ClientPlatformStore(store)
        if platform_store.display(current).get(client) != client_platform:
            platforms = platform_store
    if (
        current.get("client_versions", {}).get(client) != reported
        or (label is not None and current.get("client_labels", {}).get(client) != label)
        or platforms is not None
    ):

        def change(value):
            value.setdefault("client_versions", {})[client] = reported
            if label is not None:
                value.setdefault("client_labels", {})[client] = label

        def commit():
            access.check()
            before_commit()

        def commit_metadata():
            if platforms is None:
                commit()
            else:
                try:
                    platforms.record(current, client, client_platform, commit)
                except ApprovalError, OSError, ValueError:
                    raise LibraryError("client_platform_unavailable") from None

        current = store.change_presentation(current["revision"], change, commit_metadata)
    return dict(app_version=reported, policy_revision=str(current["revision"]))
