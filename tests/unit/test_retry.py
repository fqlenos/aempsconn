"""Unit tests for the retry policy, backoff and Retry-After parsing."""

from __future__ import annotations

import math
import random
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from typing import Any

import pytest

from aempsconn import ConfigurationError, RetryPolicy
from aempsconn.http.retry import (
    DEFAULT_RETRY_STATUSES,
    compute_delay,
    is_retryable_method,
    is_retryable_status,
    parse_retry_after,
)

NOW = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)


def _seeded(seed: int) -> random.Random:
    # Reproducible jitter for assertions; the SDK itself uses the system source.
    return random.Random(seed)  # noqa: S311  # not used for security


def test_defaults_match_the_documented_policy() -> None:
    policy = RetryPolicy()
    assert policy.max_retries == 3
    assert policy.max_attempts == 4
    assert policy.backoff_factor == 0.5
    assert policy.max_backoff == 10.0
    assert policy.statuses == frozenset({429, 500, 502, 503, 504})
    assert policy.statuses == DEFAULT_RETRY_STATUSES


def test_policy_is_frozen() -> None:
    policy = RetryPolicy()
    with pytest.raises(AttributeError):
        policy.max_retries = 5  # type: ignore[misc]  # the assignment itself is under test


def test_statuses_are_normalised_to_a_frozenset() -> None:
    policy = RetryPolicy(statuses=[503, 503, 429])  # type: ignore[arg-type]  # lists are accepted
    assert policy.statuses == frozenset({429, 503})
    assert isinstance(policy.statuses, frozenset)


def test_numbers_are_normalised_to_float() -> None:
    policy = RetryPolicy(backoff_factor=1, max_backoff=2)
    assert isinstance(policy.backoff_factor, float)
    assert isinstance(policy.max_backoff, float)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_retries": -1},
        {"max_retries": 11},
        {"max_retries": True},
        {"max_retries": 1.5},
        {"backoff_factor": -0.1},
        {"backoff_factor": float("nan")},
        {"backoff_factor": "1"},
        {"max_backoff": 0},
        {"max_backoff": float("inf")},
        {"max_backoff": False},
        {"statuses": "503"},
        {"statuses": 503},
        {"statuses": [99]},
        {"statuses": [600]},
        {"statuses": [True]},
        {"statuses": ["503"]},
    ],
)
def test_invalid_policies_are_rejected(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ConfigurationError):
        RetryPolicy(**kwargs)


def test_zero_retries_disable_retrying() -> None:
    assert RetryPolicy(max_retries=0).max_attempts == 1


@pytest.mark.parametrize("attempt", range(6))
def test_backoff_stays_within_the_full_jitter_bounds(attempt: int) -> None:
    policy = RetryPolicy()
    ceiling = min(policy.max_backoff, policy.backoff_factor * 2**attempt)
    rng = _seeded(1234)
    delays = [compute_delay(attempt, policy, rng=rng) for _ in range(200)]
    assert all(delay is not None and 0.0 <= delay <= ceiling for delay in delays)
    # Full jitter spreads the delays over the whole range.
    assert max(d for d in delays if d is not None) > ceiling * 0.9
    assert min(d for d in delays if d is not None) < ceiling * 0.1


def test_backoff_is_capped_by_max_backoff() -> None:
    policy = RetryPolicy(max_retries=10, backoff_factor=0.5, max_backoff=10.0)
    rng = _seeded(7)
    delays = [compute_delay(10, policy, rng=rng) for _ in range(100)]
    assert all(delay is not None and delay <= 10.0 for delay in delays)


def test_seeded_jitter_is_reproducible() -> None:
    policy = RetryPolicy()
    first = [compute_delay(2, policy, rng=_seeded(42)) for _ in range(3)]
    second = [compute_delay(2, policy, rng=_seeded(42)) for _ in range(3)]
    assert first == second


def test_default_random_source_is_used_without_rng() -> None:
    delay = compute_delay(0, RetryPolicy())
    assert delay is not None
    assert 0.0 <= delay <= 0.5


def test_zero_backoff_factor_retries_immediately() -> None:
    assert compute_delay(3, RetryPolicy(backoff_factor=0)) == 0.0


def test_retry_after_replaces_the_backoff() -> None:
    assert compute_delay(0, RetryPolicy(), 2.0) == 2.0
    assert compute_delay(0, RetryPolicy(), 10.0) == 10.0


def test_retry_after_above_the_cap_stops_retrying() -> None:
    assert compute_delay(0, RetryPolicy(), 10.5) is None
    assert compute_delay(0, RetryPolicy(), 120.0) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [("2", 2.0), ("0", 0.0), (" 120 ", 120.0), ("007", 7.0)],
)
def test_retry_after_delta_seconds(value: str, expected: float) -> None:
    assert parse_retry_after(value, NOW) == expected


def test_retry_after_http_date_in_the_future() -> None:
    header = format_datetime(NOW + timedelta(seconds=5), usegmt=True)
    assert parse_retry_after(header, NOW) == 5.0


def test_retry_after_http_date_uses_the_current_time_by_default() -> None:
    header = format_datetime(datetime.now(UTC) + timedelta(seconds=30), usegmt=True)
    delay = parse_retry_after(header)
    assert delay is not None
    assert 25.0 <= delay <= 30.0


def test_retry_after_http_date_with_a_naive_now() -> None:
    header = format_datetime(NOW + timedelta(seconds=3), usegmt=True)
    assert parse_retry_after(header, NOW.replace(tzinfo=None)) == 3.0


def test_retry_after_naive_http_date_is_read_as_utc() -> None:
    # "-0000" marks a date whose zone is unknown; it is parsed as naive.
    assert parse_retry_after("Fri, 27 Nov 2026 12:00:04 -0000", NOW) == 4.0


def test_retry_after_in_the_past_is_ignored() -> None:
    header = format_datetime(NOW - timedelta(seconds=30), usegmt=True)
    assert parse_retry_after(header, NOW) is None


@pytest.mark.parametrize("value", ["9" * 7, "9" * 309, "1" + "0" * 5000])
def test_absurdly_long_retry_after_is_too_large(value: str) -> None:
    # Such values would overflow float() or exceed int()'s digit limit.
    delay = parse_retry_after(value, NOW)
    assert delay == math.inf
    assert compute_delay(0, RetryPolicy(), delay) is None


def test_leading_zeros_do_not_count_as_digits() -> None:
    assert parse_retry_after("0000000005", NOW) == 5.0
    assert parse_retry_after("0" * 5000, NOW) == 0.0
    assert parse_retry_after("0" * 5000 + "7", NOW) == 7.0
    assert parse_retry_after("999999", NOW) == 999_999.0


@pytest.mark.parametrize("value", [None, "", "   ", "-1", "1.5", "soon", "Mon, 99 Foo 2026", "²"])
def test_invalid_retry_after_is_ignored(value: str | None) -> None:
    assert parse_retry_after(value, NOW) is None


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_default_retryable_statuses(status: int) -> None:
    assert is_retryable_status(status, RetryPolicy())


@pytest.mark.parametrize("status", [200, 204, 301, 400, 401, 403, 404, 501, 520])
def test_other_statuses_are_not_retried(status: int) -> None:
    assert not is_retryable_status(status, RetryPolicy())


def test_custom_statuses_replace_the_defaults() -> None:
    policy = RetryPolicy(statuses=frozenset({520}))
    assert is_retryable_status(520, policy)
    assert not is_retryable_status(503, policy)


@pytest.mark.parametrize(
    ("method", "idempotent", "expected"),
    [
        ("GET", None, True),
        ("get", None, True),
        ("HEAD", None, True),
        ("POST", None, False),
        ("PUT", None, False),
        ("POST", True, True),
        ("GET", False, False),
    ],
)
def test_retryable_methods(method: str, idempotent: bool | None, expected: bool) -> None:
    assert is_retryable_method(method, idempotent) is expected


@pytest.mark.parametrize("digits", [400, 4301, 5000])
def test_huge_integer_backoff_settings_are_configuration_errors(digits: int) -> None:
    huge = 10 ** (digits - 1)
    with pytest.raises(ConfigurationError, match="backoff_factor"):
        RetryPolicy(backoff_factor=huge)
    with pytest.raises(ConfigurationError, match="max_backoff"):
        RetryPolicy(max_backoff=huge)
