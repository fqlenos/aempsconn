"""Unit tests for pagination: page math, consistency checks and the state machine."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import pytest

from aempsconn import (
    CimaTimeoutError,
    ClientClosedError,
    HTTPStatusError,
    Page,
    PagedResult,
    PaginationError,
    ResponseValidationError,
)
from aempsconn.http.pagination import expected_items, page_count

SIZE = 200


def envelope(total: int, number: int, count: int, size: int = SIZE) -> dict[str, Any]:
    return {
        "totalFilas": total,
        "pagina": number,
        "tamanioPagina": size,
        "resultados": [{"n": (number - 1) * size + i} for i in range(count)],
    }


class FakeCima:
    """Serves consistent pages for ``total`` results and records the pages requested."""

    def __init__(self, total: int, size: int = SIZE) -> None:
        self.total = total
        self.size = size
        self.requested: list[int] = []
        self.overrides: dict[int, object] = {}
        self.failures: dict[int, Exception] = {}
        self._lock = threading.Lock()

    def __call__(self, number: int) -> object:
        with self._lock:
            self.requested.append(number)
        if number in self.failures:
            raise self.failures[number]
        if number in self.overrides:
            return self.overrides[number]
        return envelope(self.total, number, expected_items(number, self.total, self.size))


def parse(raw: object) -> int:
    assert isinstance(raw, dict)
    value = raw["n"]
    assert isinstance(value, int)
    return value


def result(cima: Callable[[int], object], **kwargs: Any) -> PagedResult[int]:
    return PagedResult(cima, parse, **kwargs)


@pytest.mark.parametrize(
    ("total", "pages"),
    [(0, 0), (1, 1), (199, 1), (200, 1), (201, 2), (401, 3), (25_560, 128)],
)
def test_page_count(total: int, pages: int) -> None:
    assert page_count(total, SIZE) == pages


@pytest.mark.parametrize(
    ("number", "total", "expected"),
    [
        (1, 0, 0),
        (1, 1, 1),
        (1, 199, 199),
        (1, 200, 200),
        (2, 200, 0),
        (1, 201, 200),
        (2, 201, 1),
        (3, 401, 1),
        (127, 25_560, 200),
        (128, 25_560, 160),
        (129, 25_560, 0),
    ],
)
def test_expected_items(number: int, total: int, expected: int) -> None:
    assert expected_items(number, total, SIZE) == expected


@pytest.mark.parametrize(
    ("total", "requests"),
    [(0, 1), (1, 1), (199, 1), (200, 1), (201, 2), (401, 3), (25_560, 128)],
)
def test_iteration_requests_exactly_the_needed_pages(total: int, requests: int) -> None:
    cima = FakeCima(total)
    items = list(result(cima))
    assert items == list(range(total))
    assert cima.requested == list(range(1, requests + 1))


def test_nothing_is_requested_before_use() -> None:
    cima = FakeCima(401)
    paged = result(cima)
    assert cima.requested == []
    assert iter(paged) is paged


def test_total_reads_page_one_only_once() -> None:
    cima = FakeCima(401)
    paged = result(cima)
    assert paged.total == 401
    assert paged.total == 401
    assert cima.requested == [1]
    assert next(paged) == 0
    assert cima.requested == [1]


def test_first_page() -> None:
    cima = FakeCima(401)
    paged = result(cima)
    page = paged.first_page()
    assert page == Page(number=1, size=SIZE, total=401, items=tuple(range(200)))
    assert paged.first_page() is page
    assert cima.requested == [1]


def test_pages_yields_every_page_in_order() -> None:
    cima = FakeCima(401)
    pages = list(result(cima).pages())
    assert [page.number for page in pages] == [1, 2, 3]
    assert [len(page.items) for page in pages] == [200, 200, 1]
    assert all(page.total == 401 and page.size == SIZE for page in pages)


def test_pages_and_items_cannot_be_mixed() -> None:
    paged = result(FakeCima(401))
    next(paged)
    with pytest.raises(RuntimeError, match="not both"):
        paged.pages()
    other = result(FakeCima(401))
    pages = other.pages()
    with pytest.raises(RuntimeError, match="not both"):
        next(other)
    assert next(pages).number == 1


def test_explicit_page_fetches_only_that_page() -> None:
    cima = FakeCima(401)
    paged = result(cima, page=2)
    assert list(paged) == list(range(200, 400))
    assert cima.requested == [2]
    assert paged.total == 401
    assert paged.first_page().number == 2


def test_explicit_last_page() -> None:
    cima = FakeCima(401)
    assert list(result(cima, page=3)) == [400]
    assert cima.requested == [3]


def test_explicit_page_past_the_end_is_empty() -> None:
    cima = FakeCima(401)
    cima.overrides[9] = envelope(0, 9, 0)
    paged = result(cima, page=9)
    assert list(paged) == []
    assert paged.total == 0


@pytest.mark.parametrize(("page", "workers"), [(0, 1), (-1, 1), (None, 0), (None, 5)])
def test_invalid_arguments(page: int | None, workers: int) -> None:
    with pytest.raises(ValueError, match="must be"):
        PagedResult(FakeCima(1), parse, page=page, max_workers=workers)


# --- consistency checks -------------------------------------------------------


def test_short_middle_page_raises() -> None:
    cima = FakeCima(401)
    cima.overrides[2] = envelope(401, 2, 150)
    paged = result(cima)
    with pytest.raises(PaginationError) as info:
        list(paged)
    assert (info.value.page, info.value.expected, info.value.received) == (2, 200, 150)
    assert cima.requested == [1, 2]


def test_empty_page_before_the_end_raises() -> None:
    cima = FakeCima(401)
    cima.overrides[2] = envelope(0, 2, 0)
    with pytest.raises(PaginationError) as info:
        list(result(cima))
    assert (info.value.page, info.value.expected, info.value.received) == (2, 200, 0)


def test_wrong_last_page_count_raises() -> None:
    cima = FakeCima(401)
    cima.overrides[3] = envelope(401, 3, 2)
    with pytest.raises(PaginationError) as info:
        list(result(cima))
    assert (info.value.page, info.value.expected, info.value.received) == (3, 1, 2)


def test_overfull_first_page_raises() -> None:
    cima = FakeCima(5)
    cima.overrides[1] = envelope(5, 1, 6)
    with pytest.raises(PaginationError) as info:
        result(cima).first_page()
    assert (info.value.page, info.value.expected, info.value.received) == (1, 5, 6)


def test_items_with_zero_total_raise() -> None:
    cima = FakeCima(0)
    cima.overrides[1] = envelope(0, 1, 3)
    with pytest.raises(PaginationError):
        list(result(cima))


def test_changing_total_on_later_pages_is_ignored() -> None:
    cima = FakeCima(401)
    cima.overrides[2] = {**envelope(401, 2, 200), "totalFilas": 999}
    assert len(list(result(cima))) == 401


def test_changed_page_size_raises() -> None:
    cima = FakeCima(401)
    cima.overrides[2] = envelope(401, 2, 100, size=100)
    with pytest.raises(PaginationError) as info:
        list(result(cima))
    assert (info.value.page, info.value.expected, info.value.received) == (2, 200, 100)


def test_wrong_page_number_raises() -> None:
    cima = FakeCima(401)
    cima.overrides[2] = envelope(401, 3, 200)
    with pytest.raises(PaginationError, match="instead of page 2"):
        list(result(cima))


def test_envelope_without_page_number_is_accepted() -> None:
    cima = FakeCima(3)
    body = envelope(3, 1, 3)
    del body["pagina"]
    cima.overrides[1] = body
    assert list(result(cima)) == [0, 1, 2]


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        "text",
        {"resultados": []},
        {"totalFilas": 1, "tamanioPagina": 200},
        {"totalFilas": -1, "tamanioPagina": 200, "resultados": []},
        {"totalFilas": 1, "tamanioPagina": 0, "resultados": []},
        {"totalFilas": True, "tamanioPagina": 200, "resultados": []},
        {"totalFilas": "1", "tamanioPagina": 200, "resultados": []},
        {"totalFilas": 1, "tamanioPagina": 200, "resultados": {}},
        {"totalFilas": 0, "tamanioPagina": 200, "resultados": [], "pagina": "1"},
    ],
)
def test_malformed_envelopes_raise(payload: object) -> None:
    cima = FakeCima(1)
    cima.overrides[1] = payload
    with pytest.raises(PaginationError) as info:
        list(result(cima))
    assert info.value.page == 1


def test_fetch_errors_are_wrapped_and_chained() -> None:
    cima = FakeCima(401)
    cause = HTTPStatusError("boom", method="GET", endpoint="medicamentos", status_code=500)
    cima.failures[2] = cause
    paged = result(cima)
    with pytest.raises(PaginationError) as info:
        list(paged)
    assert info.value.page == 2
    assert info.value.__cause__ is cause


def test_parse_errors_on_page_one_are_not_wrapped() -> None:
    # Decision: like a fetch failure, nothing was returned yet.
    cause = ResponseValidationError("bad item", method="GET", endpoint="medicamentos")

    def failing(raw: object) -> int:
        raise cause

    with pytest.raises(ResponseValidationError) as info:
        list(PagedResult(FakeCima(3), failing))
    assert info.value is cause
    assert not isinstance(info.value, PaginationError)


def test_parse_errors_on_an_explicit_page_are_not_wrapped() -> None:
    cause = ResponseValidationError("bad item")

    def failing(raw: object) -> int:
        raise cause

    with pytest.raises(ResponseValidationError) as info:
        PagedResult(FakeCima(401), failing, page=2).first_page()
    assert info.value is cause


def test_parse_errors_on_later_pages_are_wrapped() -> None:
    cause = ResponseValidationError(
        "the response does not match the expected structure (ValidationError)",
        method="GET",
        endpoint="medicamentos",
    )

    def failing_after_page_one(raw: object) -> int:
        value = parse(raw)
        if value >= SIZE:
            raise cause
        return value

    paged = PagedResult(FakeCima(401), failing_after_page_one, method="GET", endpoint="medicamentos")
    with pytest.raises(PaginationError) as info:
        list(paged)
    assert info.value.__cause__ is cause
    assert info.value.page == 2
    assert str(info.value) == (
        "GET medicamentos: page 2 holds invalid results: "
        "the response does not match the expected structure (ValidationError) (page: 2)"
    )


def test_client_closed_is_not_wrapped() -> None:
    cima = FakeCima(3)
    cima.failures[1] = ClientClosedError("closed")
    with pytest.raises(ClientClosedError):
        list(result(cima))


def test_unexpected_errors_propagate_unchanged() -> None:
    cima = FakeCima(3)
    cima.failures[1] = KeyError("bug")
    with pytest.raises(KeyError):
        list(result(cima))


# --- state machine ------------------------------------------------------------


def test_exhausted_result_keeps_stopping() -> None:
    paged = result(FakeCima(2))
    assert list(paged) == [0, 1]
    with pytest.raises(StopIteration):
        next(paged)
    assert list(paged) == []
    assert paged.total == 2


def test_failed_result_keeps_raising_the_same_error() -> None:
    # Decision: a failed result never looks exhausted; get(...) again retries.
    cima = FakeCima(401)
    cima.failures[2] = HTTPStatusError("boom", status_code=503)
    paged = result(cima)
    consumed = [next(paged) for _ in range(200)]
    assert consumed == list(range(200))
    with pytest.raises(PaginationError) as first:
        next(paged)
    with pytest.raises(PaginationError) as second:
        next(paged)
    with pytest.raises(PaginationError) as third:
        list(paged)
    assert second.value is first.value
    assert third.value is first.value
    assert paged.total == 401
    assert cima.requested == [1, 2]


def test_failed_page_view_keeps_raising_the_same_error() -> None:
    cima = FakeCima(401)
    cima.failures[3] = HTTPStatusError("boom", status_code=503)
    paged = result(cima)
    pages = paged.pages()
    assert [page.number for page in (next(pages), next(pages))] == [1, 2]
    with pytest.raises(PaginationError) as first:
        next(pages)
    with pytest.raises(PaginationError) as again:
        next(pages)
    with pytest.raises(PaginationError) as from_pages:
        paged.pages()
    assert again.value is first.value
    assert from_pages.value is first.value
    assert cima.requested == [1, 2, 3]


def test_failed_first_page_is_remembered() -> None:
    cima = FakeCima(3)
    cause = HTTPStatusError("boom", status_code=500)
    cima.failures[1] = cause
    paged = result(cima)
    with pytest.raises(HTTPStatusError) as first:
        _ = paged.total
    with pytest.raises(HTTPStatusError) as second:
        paged.first_page()
    assert first.value is cause
    assert second.value is first.value
    with pytest.raises(HTTPStatusError) as from_items:
        next(paged)
    assert from_items.value is cause
    assert cima.requested == [1]


def test_failed_first_page_is_raised_by_pages() -> None:
    cima = FakeCima(3)
    cause = HTTPStatusError("boom", status_code=500)
    cima.failures[1] = cause
    paged = result(cima)
    with pytest.raises(HTTPStatusError):
        paged.first_page()
    with pytest.raises(HTTPStatusError) as info:
        paged.pages()
    assert info.value is cause
    assert cima.requested == [1]


def test_failed_first_page_during_iteration() -> None:
    cima = FakeCima(3)
    cima.failures[1] = HTTPStatusError("boom", status_code=500)
    paged = result(cima)
    with pytest.raises(HTTPStatusError) as first:
        next(paged)
    with pytest.raises(HTTPStatusError) as second:
        next(paged)
    assert second.value is first.value
    assert cima.requested == [1]


def test_first_page_fetch_error_is_not_wrapped() -> None:
    # Decision: nothing was returned yet, so the original error is raised.
    cima = FakeCima(401)
    cause = CimaTimeoutError("slow", method="GET", endpoint="medicamentos")
    cima.failures[1] = cause
    with pytest.raises(CimaTimeoutError) as info:
        list(result(cima))
    assert info.value is cause
    assert not isinstance(info.value, PaginationError)


def test_explicit_page_fetch_error_is_not_wrapped() -> None:
    cima = FakeCima(401)
    cause = HTTPStatusError("boom", status_code=503)
    cima.failures[2] = cause
    with pytest.raises(HTTPStatusError) as info:
        list(result(cima, page=2))
    assert info.value is cause


def test_inconsistent_first_page_is_a_pagination_error() -> None:
    cima = FakeCima(401)
    cima.overrides[1] = envelope(401, 1, 150)
    with pytest.raises(PaginationError) as info:
        result(cima).first_page()
    assert (info.value.page, info.value.expected, info.value.received) == (1, 200, 150)


def test_prefetch_first_page_error_is_not_wrapped() -> None:
    cima = FakeCima(1_001)
    cause = HTTPStatusError("boom", status_code=500)
    cima.failures[1] = cause
    with pytest.raises(HTTPStatusError):
        list(result(cima, max_workers=4))
    assert cima.requested == [1]


def test_close_before_use() -> None:
    cima = FakeCima(3)
    paged = result(cima)
    paged.close()
    paged.close()
    assert list(paged) == []
    with pytest.raises(RuntimeError, match="closed"):
        _ = paged.total
    assert cima.requested == []


def test_close_mid_iteration_stops_and_keeps_page_one() -> None:
    cima = FakeCima(401)
    paged = result(cima)
    assert next(paged) == 0
    paged.close()
    assert list(paged) == []
    assert paged.total == 401
    assert cima.requested == [1]


def test_pages_view_stops_after_close() -> None:
    paged = result(FakeCima(401))
    pages = paged.pages()
    assert next(pages).number == 1
    paged.close()
    assert list(pages) == []


# --- prefetch -----------------------------------------------------------------


@pytest.mark.parametrize("workers", [2, 3, 4])
def test_prefetch_keeps_the_order(workers: int) -> None:
    cima = FakeCima(1_001)
    assert list(result(cima, max_workers=workers)) == list(range(1_001))
    assert sorted(cima.requested) == [1, 2, 3, 4, 5, 6]


def test_prefetch_single_page_needs_no_executor() -> None:
    cima = FakeCima(150)
    assert len(list(result(cima, max_workers=4))) == 150
    assert cima.requested == [1]


def test_prefetch_failure_raises_and_stops() -> None:
    cima = FakeCima(1_001)
    cima.failures[3] = HTTPStatusError("boom", status_code=500)
    paged = result(cima, max_workers=2)
    with pytest.raises(PaginationError) as info:
        list(paged)
    assert info.value.page == 3
    with pytest.raises(PaginationError) as again:
        list(paged)
    assert again.value is info.value


def test_prefetch_close_cancels_the_pending_pages() -> None:
    cima = FakeCima(2_001)
    paged = result(cima, max_workers=2)
    assert next(paged) == 0
    for _ in range(200):
        next(paged)
    paged.close()
    assert list(paged) == []
    # Page 1, page 2 (being consumed) and at most two prefetched pages.
    assert max(cima.requested) <= 4


# --- messages -------------------------------------------------------------------------

HINT = "the results may have changed during the iteration; call get() again"


def operation_result(cima: Callable[[int], object], **kwargs: Any) -> PagedResult[int]:
    return PagedResult(cima, parse, method="GET", endpoint="medicamentos", **kwargs)


def test_fetch_error_message_names_the_operation_and_the_cause() -> None:
    cima = FakeCima(401)
    cima.failures[2] = HTTPStatusError(
        "CIMA returned HTTP 503",
        method="GET",
        endpoint="medicamentos",
        status_code=503,
        body="<html>secret page body</html>",
    )
    with pytest.raises(PaginationError) as info:
        list(operation_result(cima))
    error = info.value
    assert (error.method, error.endpoint, error.page) == ("GET", "medicamentos", 2)
    assert str(error) == "GET medicamentos: page 2 could not be retrieved: CIMA returned HTTP 503 (page: 2)"
    assert "secret" not in str(error)


def test_fetch_error_message_without_a_cause_message_uses_its_type() -> None:
    cima = FakeCima(401)
    cima.failures[2] = CimaTimeoutError("")
    with pytest.raises(PaginationError) as info:
        list(operation_result(cima))
    assert str(info.value) == "GET medicamentos: page 2 could not be retrieved: CimaTimeoutError (page: 2)"


def test_fetch_error_message_never_shows_credentials() -> None:
    cima = FakeCima(401)
    cima.failures[2] = CimaTimeoutError("proxy http://user:pa55@proxy:3128 timed out")
    with pytest.raises(PaginationError) as info:
        list(operation_result(cima))
    assert "pa55" not in str(info.value)
    assert "http://***@proxy:3128" in str(info.value)


def test_inconsistent_later_page_message_has_a_hint() -> None:
    cima = FakeCima(401)
    cima.overrides[2] = envelope(401, 2, 150)
    with pytest.raises(PaginationError) as info:
        list(operation_result(cima))
    assert str(info.value) == (
        f"GET medicamentos: page 2 returned 150 of the 200 expected results; {HINT} "
        "(page: 2; expected: 200; received: 150)"
    )


@pytest.mark.parametrize(
    ("override", "message"),
    [
        (envelope(401, 2, 100, size=100), "page 2 has page size 100 instead of 200"),
        (envelope(401, 3, 200), "CIMA returned page 3 instead of page 2"),
        ("text", "page 2: the response has no pagination envelope"),
        ({"totalFilas": 401}, "page 2: the pagination envelope is malformed"),
    ],
)
def test_every_later_page_inconsistency_has_the_hint(override: object, message: str) -> None:
    cima = FakeCima(401)
    cima.overrides[2] = override
    with pytest.raises(PaginationError) as info:
        list(operation_result(cima))
    assert str(info.value).startswith(f"GET medicamentos: {message}; {HINT} (page: 2")


def test_inconsistent_first_page_message_has_no_hint() -> None:
    cima = FakeCima(5)
    cima.overrides[1] = envelope(5, 1, 6)
    with pytest.raises(PaginationError) as info:
        operation_result(cima).first_page()
    assert str(info.value) == (
        "GET medicamentos: page 1 returned 6 results instead of the 5 expected (page: 1; expected: 5; received: 6)"
    )


@pytest.mark.parametrize(
    ("total", "received", "message"),
    [
        (201, 0, "page 2 returned 0 of the 1 expected result"),
        (202, 1, "page 2 returned 1 of the 2 expected results"),
        (201, 2, "page 2 returned 2 results instead of the 1 expected"),
        (200, 1, "page 2 returned 1 result instead of the 0 expected"),
    ],
)
def test_a_result_count_mismatch_reads_naturally(total: int, received: int, message: str) -> None:
    cima = FakeCima(total)
    cima.overrides[2] = envelope(total, 2, received)
    with pytest.raises(PaginationError) as info:
        operation_result(cima, page=2).first_page()
    assert str(info.value).startswith(f"GET medicamentos: {message} (page: 2"), str(info.value)


def test_message_without_an_operation() -> None:
    cima = FakeCima(1)
    cima.overrides[1] = None
    with pytest.raises(PaginationError) as info:
        list(result(cima))
    assert str(info.value) == "page 1: the response has no pagination envelope (page: 1)"


# --- repr -----------------------------------------------------------------------------


def test_repr_before_use_sends_no_request() -> None:
    cima = FakeCima(401)
    paged = operation_result(cima)
    assert repr(paged) == "PagedResult(operation='GET medicamentos', pages='all', state='new')"
    assert cima.requested == []


def test_repr_shows_the_state_and_the_known_total() -> None:
    cima = FakeCima(401)
    paged = operation_result(cima)
    next(paged)
    assert repr(paged) == "PagedResult(operation='GET medicamentos', pages='all', state='streaming', total=401)"
    list(paged)
    assert repr(paged) == "PagedResult(operation='GET medicamentos', pages='all', state='exhausted', total=401)"
    assert cima.requested == [1, 2, 3]


def test_repr_of_an_explicit_page_and_of_a_closed_result() -> None:
    paged = operation_result(FakeCima(401), page=2)
    assert repr(paged) == "PagedResult(operation='GET medicamentos', page=2, state='new')"
    paged.close()
    assert repr(paged) == "PagedResult(operation='GET medicamentos', page=2, state='closed')"


def test_repr_of_a_failed_result_without_an_operation() -> None:
    cima = FakeCima(3)
    cima.failures[1] = HTTPStatusError("boom", status_code=500)
    paged = result(cima)
    with pytest.raises(HTTPStatusError):
        paged.first_page()
    assert repr(paged) == "PagedResult(pages='all', state='failed')"


def test_page_math_never_overflows() -> None:
    # A float division would raise OverflowError for such a totalFilas.
    total = 10**400
    assert page_count(total, SIZE) == 5 * 10**397
    assert expected_items(1, total, SIZE) == SIZE
    cima = FakeCima(1)
    cima.overrides[1] = envelope(total, 1, SIZE)
    paged = result(cima)
    assert paged.total == total
    assert len(paged.first_page().items) == SIZE
