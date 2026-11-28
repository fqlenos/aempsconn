"""Lazy, ordered pagination of CIMA list responses.

CIMA wraps list results in an envelope (``totalFilas``, ``pagina``,
``tamanioPagina``, ``resultados``). :class:`PagedResult` requests page 1 on
first use, computes the page count from it and requests the following pages
in order, optionally prefetching up to four at a time. Results are never
truncated silently: a later page that fails, or any page that is inconsistent,
raises :class:`~aempsconn.exceptions.PaginationError`. When the first page
cannot be retrieved or parsed, nothing has been returned yet, so its original
error (for example :class:`~aempsconn.exceptions.HTTPStatusError` or
:class:`~aempsconn.exceptions.ResponseValidationError`) is raised as is.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from enum import Enum
from typing import Generic, TypeVar

from aempsconn.constants import PAGE, PAGE_SIZE, RESULTS, TOTAL_VALUES
from aempsconn.exceptions import AempsConnError, ClientClosedError, PaginationError

__all__ = ["MAX_PREFETCH", "Page", "PagedResult"]

T = TypeVar("T")

MAX_PREFETCH = 4
"""Largest number of page requests kept in flight while prefetching."""

PageFetcher = Callable[[int], object]
"""Returns the decoded JSON envelope of the given page number."""

_CHANGED_HINT = "the results may have changed during the iteration; call get() again"


@dataclass(frozen=True, slots=True)
class Page(Generic[T]):
    """One page of a paginated CIMA result.

    Attributes:
        number: The 1-based page number.
        size: The page size reported by CIMA (``tamanioPagina``).
        total: The total number of results, as reported on the first page
            requested (``totalFilas``).
        items: The parsed results of this page, in CIMA order.
    """

    number: int
    size: int
    total: int
    items: tuple[T, ...]


@dataclass(frozen=True, slots=True)
class _Envelope:
    total: int
    size: int
    number: int | None
    results: list[object]


class _State(Enum):
    NEW = "new"
    STREAMING = "streaming"
    EXHAUSTED = "exhausted"
    FAILED = "failed"
    CLOSED = "closed"


def page_count(total: int, size: int) -> int:
    """Return the number of pages needed for ``total`` results of ``size`` each."""
    # Integer arithmetic: a float division overflows for a huge totalFilas.
    return -(-total // size) if total > 0 else 0


def expected_items(number: int, total: int, size: int) -> int:
    """Return how many results page ``number`` must contain.

    Every page before the last is full, the last one holds the remainder and a
    page past the end is empty.
    """
    pages = page_count(total, size)
    if number < pages:
        return size
    if number == pages:
        return total - (pages - 1) * size
    return 0


def _count(value: object, minimum: int) -> int | None:
    """Return ``value`` when it is an integer >= ``minimum``, otherwise ``None``."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= minimum:
        return value
    return None


def _envelope(payload: object) -> _Envelope | str:
    """Return the envelope of ``payload``, or why it is not a valid envelope."""
    if not isinstance(payload, dict):
        return "the response has no pagination envelope"
    total = _count(payload.get(TOTAL_VALUES), 0)
    size = _count(payload.get(PAGE_SIZE), 1)
    results = payload.get(RESULTS)
    reported = payload.get(PAGE)
    reported_number = _count(reported, 0)
    if (
        total is None
        or size is None
        or not isinstance(results, list)
        or (reported is not None and reported_number is None)
    ):
        return "the pagination envelope is malformed"
    return _Envelope(total=total, size=size, number=reported_number, results=results)


def _count_against(received: int, expected: int) -> str:
    """Phrase a result count that differs from the expected one."""
    if received < expected:
        return f"{received} of the {expected} expected {_results(expected)}"
    return f"{received} {_results(received)} instead of the {expected} expected"


def _results(count: int) -> str:
    return "result" if count == 1 else "results"


def _reason(err: AempsConnError) -> str:
    """Return the message of ``err`` without its operation prefix."""
    return err.message or type(err).__name__


class _PageView(Iterator[Page[T]]):
    """The iterator returned by :meth:`PagedResult.pages`.

    It is not a generator, so that after a failure every call raises the
    stored error again instead of stopping.
    """

    def __init__(self, next_page: Callable[[], Page[T] | None]) -> None:
        self._next_page = next_page

    def __next__(self) -> Page[T]:
        page = self._next_page()
        if page is None:
            raise StopIteration
        return page


class PagedResult(Iterator[T]):
    """A lazy, ordered iterator over every result of a CIMA list operation.

    Nothing is requested until the first item, page or :attr:`total` is
    needed. Then page 1 is requested; the number of pages is
    ``ceil(totalFilas / tamanioPagina)`` from that page, and no page past the
    end is ever requested. With ``max_workers > 1`` up to that many following
    pages are requested concurrently, and results are still yielded in page
    order.

    When a later page fails, or any page does not hold the expected number of
    results, a :class:`~aempsconn.exceptions.PaginationError` naming the
    operation and the page is raised, chained from the cause; results are never
    truncated silently. A failure retrieving the first page requested, or
    parsing its results, raises the original SDK error instead, because no
    result was returned yet. After a failure the result keeps raising the same
    error from iteration and :meth:`pages`; call ``get(...)`` again to retry.

    A result is consumed either item by item (iterating it) or page by page
    (:meth:`pages`), not both. It is not meant to be shared between threads.

    Args:
        fetch: Returns the decoded JSON envelope of a page number.
        parse: Converts one raw result into the returned type.
        page: When given, only this page is requested.
        max_workers: Pages requested concurrently (1 = sequential, at most 4).
        method: HTTP method of the operation, used in messages.
        endpoint: Endpoint path of the operation, used in messages.
    """

    def __init__(
        self,
        fetch: PageFetcher,
        parse: Callable[[object], T],
        *,
        page: int | None = None,
        max_workers: int = 1,
        method: str | None = None,
        endpoint: str | None = None,
    ) -> None:
        """Create the result; no request is sent yet."""
        if not 1 <= max_workers <= MAX_PREFETCH:
            raise ValueError(f"max_workers must be between 1 and {MAX_PREFETCH}")
        if page is not None and page < 1:
            raise ValueError("page must be a positive integer")
        self._fetch = fetch
        self._parse = parse
        self._start = page if page is not None else 1
        self._single = page is not None
        self._max_workers = max_workers
        self._method = method
        self._endpoint = endpoint
        self._state = _State.NEW
        self._first: Page[T] | None = None
        self._error: BaseException | None = None
        self._stream: Generator[Page[T], None, None] | None = None
        self._mode: str | None = None
        self._buffer: deque[T] = deque()

    def __repr__(self) -> str:
        """Return the operation, the pages requested, the state and the total once known.

        No request is sent.
        """
        parts = []
        operation = " ".join(part for part in (self._method, self._endpoint) if part)
        if operation:
            parts.append(f"operation={operation!r}")
        parts.append(f"page={self._start}" if self._single else "pages='all'")
        parts.append(f"state={self._state.value!r}")
        if self._first is not None:
            parts.append(f"total={self._first.total}")
        return f"{type(self).__name__}({', '.join(parts)})"

    @property
    def total(self) -> int:
        """The total number of results reported by CIMA (requests page 1 if needed)."""
        return self.first_page().total

    def first_page(self) -> Page[T]:
        """Return the first page requested, fetching it if needed.

        It does not advance the iteration.

        Raises:
            AempsConnError: The original error (for example
                :class:`~aempsconn.exceptions.HTTPStatusError`) if the page
                cannot be retrieved or its results cannot be parsed; the same
                error is raised again on every later call.
            PaginationError: If the page is inconsistent.
            RuntimeError: If the result was closed before the page was fetched.
        """
        if self._first is not None:
            return self._first
        if self._state is _State.FAILED and self._error is not None:
            raise self._error
        if self._state is _State.CLOSED:
            raise RuntimeError("the paginated result is closed")
        try:
            self._first = self._load(self._start, None)
        except AempsConnError as err:
            self._fail(err)
            raise
        return self._first

    def pages(self) -> Iterator[Page[T]]:
        """Return an iterator over the remaining pages, in order.

        Raises:
            AempsConnError: The stored error, when the result already failed.
            RuntimeError: If items were already consumed by iterating the result.
        """
        self._raise_failure()
        self._claim("pages")
        return _PageView(self._next_page)

    def close(self) -> None:
        """Stop the iteration and cancel any prefetched page requests.

        Useful to abandon a result early, for example after reading the first
        items with ``max_workers > 1``. Later iteration stops at once; calling
        it again has no effect.
        """
        if self._state is _State.CLOSED:
            return
        self._state = _State.CLOSED
        self._buffer.clear()
        if self._stream is not None:
            self._stream.close()

    def __next__(self) -> T:
        """Return the next result, requesting the next page when needed.

        Raises:
            AempsConnError: The original error if the first page cannot be
                retrieved or parsed.
            PaginationError: If a later page fails, or any page is inconsistent.
            StopIteration: When every result was returned, or after
                :meth:`close`.

        After a failure, every call raises the same error again.
        """
        self._raise_failure()
        self._claim("items")
        while True:
            if self._buffer:
                return self._buffer.popleft()
            page = self._next_page()
            if page is None:
                raise StopIteration
            self._buffer = deque(page.items)

    def _fail(self, err: BaseException) -> None:
        self._state = _State.FAILED
        self._error = err
        self._buffer.clear()

    def _raise_failure(self) -> None:
        if self._state is _State.FAILED and self._error is not None:
            raise self._error

    def _claim(self, mode: str) -> None:
        if self._mode is None:
            self._mode = mode
        elif self._mode != mode:
            raise RuntimeError("a paginated result is consumed either item by item or page by page, not both")

    def _next_page(self) -> Page[T] | None:
        self._raise_failure()
        if self._state in {_State.EXHAUSTED, _State.CLOSED}:
            return None
        if self._stream is None:
            self._stream = self._generate()
            self._state = _State.STREAMING
        try:
            return next(self._stream)
        except StopIteration:
            self._state = _State.EXHAUSTED
            return None
        except BaseException as err:
            self._fail(err)
            raise

    def _generate(self) -> Generator[Page[T], None, None]:
        first = self.first_page()
        yield first
        if self._single:
            return
        last = page_count(first.total, first.size)
        if last <= 1:
            return
        if self._max_workers == 1:
            for number in range(2, last + 1):
                yield self._load(number, first)
            return
        yield from self._prefetch(first, last)

    def _prefetch(self, first: Page[T], last: int) -> Generator[Page[T], None, None]:
        executor = ThreadPoolExecutor(max_workers=self._max_workers, thread_name_prefix="aempsconn-page")
        pending: deque[Future[Page[T]]] = deque()
        upcoming = 2
        try:
            while upcoming <= last and len(pending) < self._max_workers:
                pending.append(executor.submit(self._load, upcoming, first))
                upcoming += 1
            while pending:
                page = pending.popleft().result()
                if upcoming <= last:
                    pending.append(executor.submit(self._load, upcoming, first))
                    upcoming += 1
                yield page
        finally:
            for future in pending:
                future.cancel()
            executor.shutdown(wait=False, cancel_futures=True)

    def _error_for(
        self,
        message: str,
        number: int,
        *,
        expected: int | None = None,
        received: int | None = None,
    ) -> PaginationError:
        return PaginationError(
            message,
            method=self._method,
            endpoint=self._endpoint,
            page=number,
            expected=expected,
            received=received,
        )

    def _load(self, number: int, first: Page[T] | None) -> Page[T]:
        """Fetch, check and parse one page.

        Args:
            number: The page to fetch.
            first: The first page, whose total and size later pages must
                match; ``None`` when ``number`` is the first page requested.

        Raises:
            AempsConnError: The original error if the first page requested
                cannot be retrieved or its results cannot be parsed (no result
                was returned yet).
            PaginationError: If a later page cannot be retrieved or parsed, or
                the page is inconsistent.
        """
        try:
            payload = self._fetch(number)
        except ClientClosedError:
            raise
        except AempsConnError as err:
            if first is None:
                raise
            raise self._error_for(f"page {number} could not be retrieved: {_reason(err)}", number) from err
        # On a later page an inconsistency usually means that CIMA's data
        # changed between two requests; starting over gives a consistent result.
        hint = "" if first is None else f"; {_CHANGED_HINT}"
        envelope = _envelope(payload)
        if isinstance(envelope, str):
            raise self._error_for(f"page {number}: {envelope}{hint}", number)
        if envelope.number is not None and envelope.number != number:
            raise self._error_for(f"CIMA returned page {envelope.number} instead of page {number}{hint}", number)
        total = envelope.total if first is None else first.total
        size = envelope.size if first is None else first.size
        if envelope.size != size:
            raise self._error_for(
                f"page {number} has page size {envelope.size} instead of {size}{hint}",
                number,
                expected=size,
                received=envelope.size,
            )
        expected = expected_items(number, total, size)
        received = len(envelope.results)
        if received != expected:
            raise self._error_for(
                f"page {number} returned {_count_against(received, expected)}{hint}",
                number,
                expected=expected,
                received=received,
            )
        try:
            items = tuple(self._parse(raw) for raw in envelope.results)
        except AempsConnError as err:
            if first is None:
                raise
            raise self._error_for(f"page {number} holds invalid results: {_reason(err)}", number) from err
        return Page(number=number, size=size, total=total, items=items)
