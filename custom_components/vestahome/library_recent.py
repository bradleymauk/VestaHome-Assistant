"""Exact UTC sort keys for bounded Library metadata paging."""


def time_key(column):
    """Use positive integer keys, retaining all canonical UTC fractional precision."""
    return (
        f"COALESCE((CAST(strftime('%s',substr({column},1,19)) AS INTEGER)+62135596800)*1000000"
        f"+CASE WHEN substr({column},20,1)='.' THEN CAST(substr(substr({column},21,length({column})-21)||'000000',1,6) AS INTEGER) ELSE 0 END+1,1)"
    )


def rotation_ticks(timestamp):
    """Build a deterministic SQLite expression for an offset-aware ISO timestamp."""
    zone_size = f"(CASE WHEN substr({timestamp},-1)='Z' THEN 1 ELSE 6 END)"
    zone = f"substr({timestamp},-{zone_size})"
    whole = f"CAST(strftime('%s',substr({timestamp},1,19)||{zone}) AS INTEGER)"
    fraction = (
        f"(CASE WHEN substr({timestamp},20,1)='.' "
        f"THEN substr({timestamp},21,length({timestamp})-20-{zone_size}) ELSE '' END)"
    )
    return f"({whole}*10000000+CAST(substr({fraction}||'0000000',1,7) AS INTEGER))"
