"""Base classes shared by the CIMA resources."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ValidationError

from aempsconn._validation import MAX_DIGITS, is_long_number
from aempsconn.config import ClientConfig
from aempsconn.constants import PAGE
from aempsconn.exceptions import QueryValidationError, ResponseValidationError, _excerpt
from aempsconn.http.pagination import PagedResult
from aempsconn.http.transport import JSON, Transport
from aempsconn.query.operators import Filterable

__all__ = [
    "BaseModule",
    "ItemModule",
    "PagedModule",
    "Resource",
    "is_empty",
    "parse_list",
    "parse_object",
]

F = TypeVar("F", bound=Filterable)
R = TypeVar("R")
M = TypeVar("M", bound=BaseModel)

QueryParams = list[tuple[str, str]]


_SHOWN_PROBLEMS = 3
_LOCATION_SHOWN = 80


def _problems(err: TypeError | ValueError) -> str:
    """Describe why a payload was rejected, without any of its values.

    A pydantic error is summarised by the location and the type of its first
    problems, for example ``": resultados.0.nregistro: missing"``; any other
    error by its class name.
    """
    if not isinstance(err, ValidationError):
        return f" ({type(err).__name__})"
    problems = [
        f"{_excerpt('.'.join(str(part) for part in error['loc']) or '(root)', _LOCATION_SHOWN)}: {error['type']}"
        for error in err.errors(include_url=False, include_context=False, include_input=False)
    ]
    summary = ", ".join(problems[:_SHOWN_PROBLEMS])
    if len(problems) > _SHOWN_PROBLEMS:
        summary += f" and {len(problems) - _SHOWN_PROBLEMS} more"
    return f": {summary}"


def is_empty(payload: object) -> bool:
    """Whether a lookup payload means "no result" (204, an empty body or ``[]``)."""
    return payload is None or payload == []


def parse_object(model: type[M], data: object) -> M:
    """Validate one JSON object as ``model``.

    Raises:
        TypeError: If ``data`` is not a JSON object.
        pydantic.ValidationError: If the object does not fit the model.
    """
    if not isinstance(data, Mapping):
        raise TypeError(f"expected a JSON object, received {type(data).__name__}")
    return model.model_validate(data)


def parse_list(model: type[M], data: object) -> list[M]:
    """Validate a JSON array of objects as a list of ``model``.

    Raises:
        TypeError: If ``data`` is not an array of JSON objects.
        pydantic.ValidationError: If an object does not fit the model.
    """
    if not isinstance(data, list):
        raise TypeError(f"expected a JSON array, received {type(data).__name__}")
    return [parse_object(model, item) for item in data]


class Resource:
    """Base of every resource: shares the client's transport and configuration.

    Args:
        transport: The client's transport.
        config: The client's configuration.
    """

    def __init__(self, transport: Transport, config: ClientConfig) -> None:
        """Bind the resource to the client's transport and configuration."""
        self._transport = transport
        self._config = config

    @staticmethod
    def _reject_mixed(filter: Filterable | None, keywords: Mapping[str, object]) -> None:
        """Raise when a legacy filter is combined with keyword arguments.

        Raises:
            QueryValidationError: If ``filter`` and any keyword argument are given.
        """
        if filter is None:
            return
        given = sorted(name for name, value in keywords.items() if value is not None)
        if given:
            raise QueryValidationError(
                f"a filter object cannot be combined with keyword arguments ({', '.join(given)})",
                parameter="filter",
                accepted="either a filter object or keyword arguments, not both",
            )

    @staticmethod
    def _check_filter(
        filter: object,
        expected: type[Filterable] | tuple[type[Filterable], ...],
    ) -> None:
        """Raise when a legacy filter is not of the class this operation reads.

        A filter of another class would send parameters that this endpoint
        does not document, and CIMA would ignore them silently.

        Raises:
            QueryValidationError: If ``filter`` is neither ``None`` nor an
                instance of ``expected``. Nothing is sent.
        """
        if filter is None or isinstance(filter, expected):
            return
        classes = expected if isinstance(expected, tuple) else (expected,)
        names = " or ".join(cls.__name__ for cls in classes)
        raise QueryValidationError(
            f"the filter must be a {names}, not a {type(filter).__name__}",
            parameter="filter",
            accepted=" or ".join(f"aempsconn.query.{cls.__name__}" for cls in classes),
        )

    @staticmethod
    def _parser(parse: Callable[[object], R], method: str, path: str) -> Callable[[object], R]:
        """Wrap ``parse`` so that invalid payloads raise ``ResponseValidationError``."""

        def parse_checked(data: object) -> R:
            try:
                return parse(data)
            except (TypeError, ValueError) as err:
                raise ResponseValidationError(
                    f"the response does not match the expected structure{_problems(err)}",
                    method=method,
                    endpoint=path,
                ) from err

        return parse_checked

    def _get_json(self, path: str, params: Sequence[tuple[str, str]] | None = None) -> object:
        """Send a GET request and decode the JSON body (``None`` for 204 or empty)."""
        return self._transport.request("GET", path, params=params, accept=JSON).json()

    def _get_item(
        self,
        path: str,
        params: Sequence[tuple[str, str]] | None,
        parse: Callable[[object], R],
    ) -> R | None:
        """Send a GET lookup and parse the result; ``None`` when CIMA has no result.

        Raises:
            ResponseValidationError: If the payload does not fit the model.
        """
        payload = self._get_json(path, params)
        if is_empty(payload):
            return None
        return self._parser(parse, "GET", path)(payload)

    def _get_text(
        self,
        path: str,
        params: Sequence[tuple[str, str]] | None = None,
        *,
        accept: str,
        base: Literal["rest", "documents"] = "rest",
    ) -> str | None:
        """Send a GET request and decode a text body (``None`` for 204 or empty)."""
        return self._transport.request("GET", path, params=params, accept=accept, base=base).text()

    def _paginate(
        self,
        path: str,
        params: Sequence[tuple[str, str]],
        parse: Callable[[object], R],
        *,
        method: str = "GET",
        json: object | None = None,
        idempotent: bool | None = None,
    ) -> PagedResult[R]:
        """Return a lazy paginated result for a list operation.

        Every page request sends ``pagina`` explicitly, page 1 included
        (``pagina=1``), after the other parameters: CIMA answers some list
        operations with an empty response (HTTP 204) when no parameter at all
        is sent, for example ``medicamentos``. A ``pagina`` parameter in
        ``params`` selects that single page; otherwise pages 1 to n are
        requested as the result is iterated.

        Raises:
            QueryValidationError: If ``pagina`` is not a single positive integer.
        """
        query, page = _split_page(params)

        def fetch(number: int) -> object:
            page_query = [*query, (PAGE, str(number))]
            return self._transport.request(method, path, params=page_query, json=json, idempotent=idempotent).json()

        operation = method.upper()
        return PagedResult(
            fetch,
            self._parser(parse, operation, path),
            page=page,
            max_workers=self._config.max_workers,
            method=operation,
            endpoint=path,
        )


def _split_page(params: Sequence[tuple[str, str]]) -> tuple[QueryParams, int | None]:
    query = [(key, value) for key, value in params if key != PAGE]
    pages = [value for key, value in params if key == PAGE]
    if not pages:
        return query, None
    text = pages[0].strip()
    # Only the significant digits are converted: int() refuses very long strings.
    significant = text.lstrip("0") or "0"
    if len(pages) > 1 or not (text.isascii() and text.isdigit()) or is_long_number(text) or int(significant) < 1:
        raise QueryValidationError(
            "invalid page number", parameter=PAGE, accepted=f"a single integer >= 1 of at most {MAX_DIGITS} digits"
        )
    return query, int(significant)


class BaseModule(Resource, ABC, Generic[F, R]):
    """A resource bound to one CIMA endpoint and one response model.

    Subclasses name the endpoint and convert one raw result into the model.
    """

    @property
    @abstractmethod
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""

    @abstractmethod
    def parse_result(self, data: object) -> R:
        """Convert one raw result into the returned type.

        Args:
            data: One decoded JSON result.

        Returns:
            The parsed result.
        """


class PagedModule(BaseModule[F, R]):
    """A list operation that returns a :class:`~aempsconn.PagedResult`."""

    def get(self, filter: F | None = None) -> PagedResult[R]:
        """Return every result matching ``filter``, lazily and in CIMA order.

        Args:
            filter: The query filter; ``None`` sends no parameters.

        Returns:
            A lazy iterator over the results, with page access and the total.
        """
        params = filter.payload if filter is not None else []
        return self._paginate(self.endpoint, params, self.parse_result)


class ItemModule(BaseModule[F, R]):
    """A lookup that returns at most one result.

    For compatibility with 1.1.1, :meth:`get` returns an iterator that yields
    the result, or nothing when CIMA has no result (204 or an empty list).
    """

    def get(self, filter: F) -> Iterator[R]:
        """Look up the result matching ``filter``.

        The request is sent when the iterator is first advanced.

        Args:
            filter: The query filter.

        Yields:
            The parsed result, if CIMA returned one.
        """
        payload = self._get_json(self.endpoint, filter.payload)
        if is_empty(payload):
            return
        yield self._parser(self.parse_result, "GET", self.endpoint)(payload)
