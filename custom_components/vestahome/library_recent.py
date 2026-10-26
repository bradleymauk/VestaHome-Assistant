"""Exact UTC microsecond sort keys for bounded metadata paging, never payloads."""


def time_key(column):
    """Use positive integer keys, retaining all canonical UTC fractional precision."""
    return (
        f"COALESCE((CAST(strftime('%s',substr({column},1,19)) AS INTEGER)+62135596800)*1000000"
        f"+CASE WHEN substr({column},20,1)='.' THEN CAST(substr(substr({column},21,length({column})-21)||'000000',1,6) AS INTEGER) ELSE 0 END+1,1)"
    )
