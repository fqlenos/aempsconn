"""Retry policy: bounded exponential backoff with full jitter and ``Retry-After``."""

from __future__ import annotations

import math
import random
import secrets
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from aempsconn.exceptions import ConfigurationError

__all__ = [
    "DEFAULT_RETRY_STATUSES",
    "MAX_RETRIES_LIMIT",
    "RetryPolicy",
    "compute_delay",
    "is_retryable_method",
    "is_retryable_status",
    "parse_retry_after",
]

DEFAULT_RETRY_STATUSES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
"""HTTP statuses retried by default."""

MAX_RETRIES_LIMIT = 10
"""Largest accepted value of :attr:`RetryPolicy.max_retries`."""

SAFE_METHODS: frozenset[str] = frozenset({"GET", "HEAD", "OPTIONS"})
"""HTTP methods that are safe to retry without an explicit idempotency flag."""

_SYSTEM_RANDOM = secrets.SystemRandom()
_MAX_DELTA_DIGITS = 6


def _finite(value: object) -> float | None:
    """Return ``value`` as a finite float, or ``None`` (wrong type, infinite, NaN or too large)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _normalise_statuses(statuses: object) -> frozenset[int]:
    if isinstance(statuses, str | bytes) or not isinstance(statuses, Collection):
        raise ConfigurationError("retry statuses must be a collection of HTTP status codes")
    result: set[int] = set()
    for status in statuses:
        if not isinstance(status, int) or isinstance(status, bool) or not 100 <= status <= 599:
            raise ConfigurationError(f"invalid retry status code: {status!r} (expected 100-599)")
        result.add(status)
    return frozenset(result)


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """How failed requests are retried.

    Only retryable requests (safe reads) are retried, and only after a
    connection error, a timeout or one of the ``statuses``. The delay before
    retry ``n`` (0-based) is a random value between 0 and
    ``min(max_backoff, backoff_factor * 2**n)`` ("full jitter"). A
    ``Retry-After`` header replaces that delay; when it asks for more than
    ``max_backoff`` seconds the request fails immediately instead of waiting.

    Attributes:
        max_retries: Number of retries after the first attempt (0-10). ``0``
            disables retries.
        backoff_factor: Base of the exponential backoff, in seconds (>= 0).
        max_backoff: Longest delay between two attempts, in seconds (> 0).
        statuses: HTTP statuses that trigger a retry.
    """

    max_retries: int = 3
    backoff_factor: float = 0.5
    max_backoff: float = 10.0
    statuses: frozenset[int] = field(default=DEFAULT_RETRY_STATUSES)

    def __post_init__(self) -> None:
        """Validate the settings and normalise ``statuses`` to a frozenset.

        Raises:
            ConfigurationError: If a value is out of range or has the wrong type.
        """
        if (
            not isinstance(self.max_retries, int)
            or isinstance(self.max_retries, bool)
            or not 0 <= self.max_retries <= MAX_RETRIES_LIMIT
        ):
            raise ConfigurationError(f"max_retries must be an integer between 0 and {MAX_RETRIES_LIMIT}")
        backoff_factor = _finite(self.backoff_factor)
        if backoff_factor is None or backoff_factor < 0:
            raise ConfigurationError("backoff_factor must be a finite number >= 0")
        max_backoff = _finite(self.max_backoff)
        if max_backoff is None or max_backoff <= 0:
            raise ConfigurationError("max_backoff must be a finite number > 0")
        object.__setattr__(self, "backoff_factor", backoff_factor)
        object.__setattr__(self, "max_backoff", max_backoff)
        object.__setattr__(self, "statuses", _normalise_statuses(self.statuses))

    @property
    def max_attempts(self) -> int:
        """Total number of attempts, the first one included."""
        return self.max_retries + 1


def is_retryable_status(status_code: int, policy: RetryPolicy) -> bool:
    """Return whether ``status_code`` is one of the policy's retryable statuses."""
    return status_code in policy.statuses


def is_retryable_method(method: str, idempotent: bool | None = None) -> bool:
    """Return whether a request may be retried.

    Args:
        method: The HTTP method.
        idempotent: Explicit idempotency of the operation. ``None`` derives it
            from the method: only safe methods (``GET``, ``HEAD``,
            ``OPTIONS``) are retried. Documented read operations sent with
            ``POST`` (``buscarEnFichaTecnica``) pass ``True``.

    Returns:
        ``True`` when the request can be sent again safely.
    """
    if idempotent is not None:
        return idempotent
    return method.upper() in SAFE_METHODS


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Parse a ``Retry-After`` header value into a delay in seconds.

    Both forms of RFC 9110 are accepted: delta-seconds (``"120"``) and an
    HTTP-date (``"Wed, 21 Oct 2015 07:28:00 GMT"``).

    Args:
        value: The raw header value, or ``None`` when the header is absent.
        now: The current time, used for the HTTP-date form. Defaults to the
            current UTC time.

    Returns:
        The delay in seconds, or ``None`` when the header is absent, invalid,
        negative or a date in the past; the computed backoff applies then.
        Delta-seconds longer than six digits (more than eleven days) are
        returned as infinity, which is always above the retry limit, instead
        of being converted.
    """
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if text.isascii() and text.isdigit():
        significant = text.lstrip("0") or "0"
        if len(significant) > _MAX_DELTA_DIGITS:
            return math.inf
        return float(int(significant))
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    current = now if now is not None else datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    delay = (when - current).total_seconds()
    return delay if delay >= 0 else None


def compute_delay(
    attempt: int,
    policy: RetryPolicy,
    retry_after: float | None = None,
    *,
    rng: random.Random | None = None,
) -> float | None:
    """Return the delay before the next attempt.

    Args:
        attempt: The 0-based index of the retry about to happen.
        policy: The retry policy.
        retry_after: The parsed ``Retry-After`` delay, if the response had one.
        rng: Random source for the jitter; defaults to the system source.

    Returns:
        The delay in seconds, or ``None`` when ``retry_after`` exceeds
        ``policy.max_backoff``, meaning that the caller must stop retrying.
    """
    if retry_after is not None:
        if retry_after > policy.max_backoff:
            return None
        return retry_after
    ceiling = min(policy.max_backoff, policy.backoff_factor * (2**attempt))
    source = rng if rng is not None else _SYSTEM_RANDOM
    return source.uniform(0.0, ceiling)
