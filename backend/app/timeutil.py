import datetime
from typing import Any, Optional

# Pakistan Standard Time (no daylight saving): the business day for order dates, deadlines and reports.
PKT = datetime.timezone(datetime.timedelta(hours=5))


def parse_aware(value: Any) -> Optional[datetime.datetime]:
    """
    Parse a stored/received ISO timestamp into a timezone-aware datetime, or None if it is unreadable.
    A value without a zone (older app builds sent the phone's local time that way) is taken as Pakistan time,
    so it can be compared with other aware datetimes instead of being silently dropped.
    """
    try:
        parsed = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=PKT)
