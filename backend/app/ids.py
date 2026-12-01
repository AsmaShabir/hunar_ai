import zlib
from typing import Any


def numeric_id(raw_id: Any) -> int:
    """
    The integer id the mobile app sees for a document id (documents may be keyed 'ord_ab12cd34',
    a client uuid, or a plain number). Deterministic across requests and server instances - the
    built-in hash() is randomised per process, which broke lookups on serverless.
    """
    if isinstance(raw_id, int):
        return raw_id
    text = str(raw_id)
    if text.isdigit():
        return int(text)
    if "_" in text:
        try:
            return int(text.split("_")[-1], 16) % 1000000
        except ValueError:
            pass
    return zlib.crc32(text.encode("utf-8")) % 1000000
