"""Date handling for CIMA responses.

CIMA serialises dates as epoch milliseconds. They are converted to timezone-aware
datetimes in Europe/Madrid, the timezone in which AEMPS records them.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BeforeValidator

__all__ = ["MADRID", "CimaDatetime", "parse_cima_datetime"]

MADRID = ZoneInfo("Europe/Madrid")
"""Timezone of the dates returned by CIMA."""

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _from_epoch_ms(value: float) -> datetime:
    try:
        return (_EPOCH + timedelta(milliseconds=value)).astimezone(MADRID)
    except (OverflowError, ValueError) as err:
        raise ValueError(f"epoch milliseconds out of range: {value!r}") from err


def _to_madrid(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=MADRID)
    return value.astimezone(MADRID)


def parse_cima_datetime(value: object) -> datetime:
    """Convert a CIMA date value to an aware datetime in Europe/Madrid.

    Args:
        value: Epoch milliseconds (``int`` or ``float``, negative values allowed),
            an ISO 8601 string or a ``datetime``. Naive strings and datetimes are
            taken as Europe/Madrid local time.

    Returns:
        The aware datetime in Europe/Madrid.

    Raises:
        ValueError: If the value has another type or cannot be converted.
    """
    if isinstance(value, bool):
        raise ValueError(f"not a CIMA date: {value!r}")
    if isinstance(value, int | float):
        return _from_epoch_ms(value)
    if isinstance(value, datetime):
        return _to_madrid(value)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.strip())
        except ValueError as err:
            raise ValueError(f"not an ISO 8601 date: {value!r}") from err
        return _to_madrid(parsed)
    raise ValueError(f"not a CIMA date: {type(value).__name__}")


CimaDatetime = Annotated[datetime, BeforeValidator(parse_cima_datetime)]
"""A ``datetime`` field that accepts CIMA epoch milliseconds (see ``parse_cima_datetime``)."""
