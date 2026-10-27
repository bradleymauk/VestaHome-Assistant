"""Exact computer commands shared by HA transport and isolated review driver."""


async def dispatch(owner, reviewer, message):
    action = message.get("action")
    extras = {
        "status": set(),
        "auto": {"revision", "enabled"},
        "edit": {"revision", "client", "publishing", "scheduling"},
        "save": {"revision", "auto_approve", "computers"},
        "revoke": {"revision", "client"},
        "restore-review": {"revision", "confirmed"},
    }
    extras["approve"] = {"revision", "client", "confirmed"}
    extras["retry-setup"] = {"confirmed"}
    if action not in extras or set(message) != {"id", "type", "action"} | extras[action]:
        raise ValueError()
    if action == "status":
        if owner.snapshot is None:
            await owner.load()
    elif action == "retry-setup":
        if message["confirmed"] is not True:
            raise ValueError()
        await owner.retry_setup()
    else:
        if (
            type(message["revision"]) is not str
            or not message["revision"].isascii()
            or not message["revision"].isdigit()
            or len(message["revision"]) > 19
            or str(int(message["revision"])) != message["revision"]
        ):
            raise ValueError()
        revision = int(message["revision"])
        reviewer_user, reviewer_token = reviewer.user_id, reviewer.token_id
        tokens = owner.tokens

        def update(value):
            if action == "save":
                rows = message["computers"]
                if (
                    type(message["auto_approve"]) is not bool
                    or value["restore_pending"]
                    or type(rows) is not list
                    or len(rows) > 256
                ):
                    raise ValueError()
                seen = set()
                for proposed in rows:
                    if (
                        type(proposed) is not dict
                        or set(proposed) != {"client", "publishing", "scheduling"}
                        or type(proposed["client"]) is not str
                        or proposed["client"] in seen
                        or any(
                            type(proposed[key]) is not bool for key in ("publishing", "scheduling")
                        )
                    ):
                        raise ValueError()
                    seen.add(proposed["client"])
                    row = value["computers"].get(proposed["client"])
                    if row is None or not row["approved"]:
                        raise ValueError()
                    row.update(publishing=proposed["publishing"], scheduling=proposed["scheduling"])
                if value["auto_approve"] != message["auto_approve"]:
                    value["auto_approve"] = message["auto_approve"]
                    value["approver_user"], value["approver_token"] = reviewer_user, reviewer_token
            elif action == "auto":
                if type(message["enabled"]) is not bool or value["restore_pending"]:
                    raise ValueError()
                value["auto_approve"] = message["enabled"]
                value["approver_user"], value["approver_token"] = (
                    reviewer_user,
                    reviewer_token,
                )
            elif action == "restore-review":
                if message["confirmed"] is not True or not value["restore_pending"]:
                    raise ValueError()
                value["restore_pending"], value["auto_approve"] = False, False
                for row in value["computers"].values():
                    row["approved"] = False
            else:
                row = value["computers"].get(message["client"])
                if row is None or value["restore_pending"]:
                    raise ValueError()
                if action == "revoke":
                    row["approved"] = False
                elif action == "approve":
                    if message["confirmed"] is not True or row["token"] not in tokens:
                        raise ValueError()
                    row["approved"] = True
                else:
                    if any(type(message[key]) is not bool for key in ("publishing", "scheduling")):
                        raise ValueError()
                    if not row["approved"]:
                        raise ValueError()
                    row.update(publishing=message["publishing"], scheduling=message["scheduling"])

        # Capture only immutable reviewer IDs before the worker. Authority is
        # checked again immediately before admission and before delivery.
        reviewer.check_owner(owner)
        await owner.change(revision, update, lambda: reviewer.check_owner(owner))
        if action == "restore-review":
            await owner.retry_setup()
    reviewer.check_owner(owner)
    return owner.status()
