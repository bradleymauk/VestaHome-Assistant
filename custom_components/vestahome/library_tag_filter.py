"""Bounded exact-tag predicates shared by board and rotation metadata queries."""


def tag_filter(tags, match_all, *, rotation=False):
    keys = [tag.key for tag in tags.tags]
    if not keys:
        return "", []
    table, owner = (
        ("rotation_tag_keys", "k.rotation_id=r.id") if rotation else ("item_tag_keys", "k.id=i.id")
    )
    selection = (
        " FROM "
        + table
        + " k WHERE "
        + owner
        + " AND k.tag_key IN ("
        + ",".join("?" for _ in keys)
        + ")"
    )
    # Avoid materializing all IDs for a common tag before an early bounded page.
    # Any-match stops at its first indexed hit; all-match still counts unique keys.
    if match_all:
        return " AND (SELECT COUNT(*)" + selection + ")=?", keys + [len(keys)]
    return " AND EXISTS(SELECT 1" + selection + ")", keys
