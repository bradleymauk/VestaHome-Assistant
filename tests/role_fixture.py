"""Synthetic role state. Real clients must use the reviewed management workflow."""

from uuid import uuid4

from custom_components.vestahome.connected_role_store import canonical


def enroll(store, expected, client, user, token, *, before_commit):
    def seed(value):
        group = str(uuid4())
        value["groups"][group] = "User"
        value["computers"][client] = dict(user=user, token=token, group=group, approved=False)

    return store.change(expected, seed, before_commit)


def set_role(store, expected, group, role, *, before_commit):
    def seed(value):
        for identity in value["groups"]:
            if canonical(value, identity) == canonical(value, group):
                value["groups"][identity] = role

    return store.change(expected, seed, before_commit)


def set_approval(store, expected, client, approved, *, before_commit):
    def seed(value):
        value["computers"][client]["approved"] = approved

    return store.change(expected, seed, before_commit)
