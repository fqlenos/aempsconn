"""Exception hierarchy of the aempsconn SDK.

Every error raised by the SDK derives from :class:`AempsConnError`. Messages
name the operation (for example ``GET medicamentos``) and never contain
credentials or complete response bodies: URL credentials are redacted and body
excerpts are sanitised and truncated.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = [
    "AempsConnError",
    "CimaConnectionError",
    "CimaTimeoutError",
    "ClientClosedError",
    "ConfigurationError",
    "HTTPStatusError",
    "PaginationError",
    "QueryValidationError",
    "RedirectError",
    "ResponseDecodeError",
    "ResponseError",
    "ResponseTooLargeError",
    "ResponseValidationError",
    "TransportError",
    "UnexpectedContentTypeError",
]

EXCERPT_LIMIT = 200
"""Maximum number of characters of a response body kept in an error."""

_URL_CREDENTIALS = re.compile(r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*://)[^/\s@?#]+@")
_WHITESPACE = re.compile(r"\s+")


def _redact(text: str) -> str:
    """Replace the user information of every URL in ``text`` with ``***``."""
    return _URL_CREDENTIALS.sub(r"\g<scheme>***@", text)


def _excerpt(body: bytes | str, limit: int = EXCERPT_LIMIT) -> str:
    """Return a short, printable excerpt of a response body.

    Bytes are decoded as UTF-8 with replacement characters. Control characters
    are removed (whitespace controls become a space), runs of whitespace are
    collapsed, URL credentials are redacted and the result is truncated to at
    most ``limit`` characters, ending with an ellipsis when truncated.

    Args:
        body: The raw response body.
        limit: Maximum length of the excerpt; must be positive.

    Returns:
        The sanitised excerpt.

    Raises:
        ValueError: If ``limit`` is not positive.
    """
    if limit < 1:
        raise ValueError("limit must be a positive number of characters")
    text = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else body
    printable = "".join(
        (" " if char.isspace() else "") if unicodedata.category(char) == "Cc" else char for char in text
    )
    cleaned = _redact(_WHITESPACE.sub(" ", printable).strip())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"


def _operation(method: str | None, endpoint: str | None) -> str:
    return " ".join(part for part in (method, endpoint) if part)


class AempsConnError(Exception):
    """Base class of every error raised by aempsconn."""

    def __init__(self, message: str = "") -> None:
        """Create the error.

        Args:
            message: Human-readable description; URL credentials are redacted.
        """
        self.message = _redact(message)
        super().__init__(self.message)

    def _context(self) -> list[str]:
        """Return extra ``key=value`` details appended to the message."""
        return []

    def __str__(self) -> str:
        """Return the message followed by the error details, without credentials."""
        context = self._context()
        if not context:
            return self.message
        details = "; ".join(context)
        return f"{self.message} ({details})" if self.message else details


class ConfigurationError(AempsConnError, ValueError):
    """Invalid or conflicting client settings."""


class QueryValidationError(AempsConnError, ValueError):
    """Invalid query parameters, detected before any request is sent."""

    def __init__(
        self,
        message: str,
        *,
        parameter: str | None = None,
        accepted: str | None = None,
    ) -> None:
        """Create the error.

        Args:
            message: Description of the problem.
            parameter: The CIMA parameter name that failed validation.
            accepted: A description of the accepted values.
        """
        super().__init__(message)
        self.parameter = parameter
        self.accepted = accepted

    def _context(self) -> list[str]:
        context = []
        if self.parameter is not None:
            context.append(f"parameter: {self.parameter}")
        if self.accepted is not None:
            context.append(f"accepted: {_redact(self.accepted)}")
        return context


class ClientClosedError(AempsConnError):
    """The client was used after :meth:`close` was called."""


class _OperationError(AempsConnError):
    """Error tied to one HTTP operation (method and endpoint path)."""

    def __init__(
        self,
        message: str,
        *,
        method: str | None = None,
        endpoint: str | None = None,
    ) -> None:
        super().__init__(message)
        self.method = method
        self.endpoint = endpoint

    def __str__(self) -> str:
        """Return ``<METHOD> <endpoint>: <message> (<details>)``."""
        text = super().__str__()
        operation = _redact(_operation(self.method, self.endpoint))
        if not operation:
            return text
        return f"{operation}: {text}" if text else operation


class TransportError(_OperationError):
    """Network-level failure before a complete response was received.

    Args:
        message: Description of the failure.
        method: HTTP method of the operation.
        endpoint: Endpoint path, relative to the base URL.
    """


class CimaTimeoutError(TransportError):
    """The connect, read or total deadline was exceeded."""


class CimaConnectionError(TransportError):
    """DNS, connection, TLS or proxy failure."""


class ResponseError(_OperationError):
    """CIMA returned a response that cannot be used."""

    def __init__(
        self,
        message: str,
        *,
        method: str | None = None,
        endpoint: str | None = None,
        status_code: int | None = None,
    ) -> None:
        """Create the error.

        Args:
            message: Description of the problem.
            method: HTTP method of the operation.
            endpoint: Endpoint path, relative to the base URL.
            status_code: HTTP status code of the response, when known.
        """
        super().__init__(message, method=method, endpoint=endpoint)
        self.status_code = status_code

    def _context(self) -> list[str]:
        context = super()._context()
        if self.status_code is not None:
            context.insert(0, f"status: {self.status_code}")
        return context


class HTTPStatusError(ResponseError):
    """A non-2xx status remained after the configured retries."""

    def __init__(
        self,
        message: str,
        *,
        method: str | None = None,
        endpoint: str | None = None,
        status_code: int | None = None,
        body: bytes | str | None = None,
    ) -> None:
        """Create the error.

        Args:
            message: Description of the problem.
            method: HTTP method of the operation.
            endpoint: Endpoint path, relative to the base URL.
            status_code: HTTP status code of the response.
            body: Response body; only a sanitised excerpt of at most 200 characters
                is kept, in ``body_excerpt``.
        """
        super().__init__(message, method=method, endpoint=endpoint, status_code=status_code)
        self.body_excerpt = _excerpt(body) if body else ""

    def _context(self) -> list[str]:
        context = super()._context()
        if self.body_excerpt:
            context.append(f"body: {self.body_excerpt}")
        return context


class UnexpectedContentTypeError(ResponseError):
    """The response content type does not match the expected one."""

    def __init__(
        self,
        message: str,
        *,
        method: str | None = None,
        endpoint: str | None = None,
        status_code: int | None = None,
        expected: str | None = None,
        received: str | None = None,
    ) -> None:
        """Create the error.

        Args:
            message: Description of the problem.
            method: HTTP method of the operation.
            endpoint: Endpoint path, relative to the base URL.
            status_code: HTTP status code of the response.
            expected: The expected media type.
            received: The received ``Content-Type`` value, if any.
        """
        super().__init__(message, method=method, endpoint=endpoint, status_code=status_code)
        self.expected = expected
        self.received = received

    def _context(self) -> list[str]:
        context = super()._context()
        if self.expected is not None:
            context.append(f"expected: {_excerpt(self.expected)}")
        context.append(f"received: {_excerpt(self.received) if self.received else 'none'}")
        return context


class ResponseTooLargeError(ResponseError):
    """The response body exceeded the configured size limit."""

    def __init__(
        self,
        message: str,
        *,
        method: str | None = None,
        endpoint: str | None = None,
        status_code: int | None = None,
        limit: int | None = None,
    ) -> None:
        """Create the error.

        Args:
            message: Description of the problem.
            method: HTTP method of the operation.
            endpoint: Endpoint path, relative to the base URL.
            status_code: HTTP status code of the response.
            limit: The size limit in bytes.
        """
        super().__init__(message, method=method, endpoint=endpoint, status_code=status_code)
        self.limit = limit

    def _context(self) -> list[str]:
        context = super()._context()
        if self.limit is not None:
            context.append(f"limit: {self.limit} bytes")
        return context


class ResponseDecodeError(ResponseError):
    """The body is malformed JSON or cannot be decoded as text."""


class ResponseValidationError(ResponseError):
    """The payload does not fit the response model.

    The pydantic validation error is chained as ``__cause__``.
    """


class RedirectError(ResponseError):
    """A redirect was refused.

    The target was on another host, port or scheme, went from https to http,
    carried credentials or was an invalid URL, or there were too many redirects.
    """


class PaginationError(_OperationError):
    """A page could not be retrieved or is inconsistent with the first page.

    The message names the operation and the page, includes the message of the
    underlying error, which is also chained as ``__cause__``, and suggests
    calling ``get()`` again when the data changed during the iteration.
    Results are never returned partially.
    """

    def __init__(
        self,
        message: str,
        *,
        method: str | None = None,
        endpoint: str | None = None,
        page: int | None = None,
        expected: int | None = None,
        received: int | None = None,
    ) -> None:
        """Create the error.

        Args:
            message: Description of the problem.
            method: HTTP method of the paginated operation.
            endpoint: Endpoint path of the paginated operation.
            page: The page number that failed.
            expected: The expected number of items on that page, when known.
            received: The number of items received, when known.
        """
        super().__init__(message, method=method, endpoint=endpoint)
        self.page = page
        self.expected = expected
        self.received = received

    def _context(self) -> list[str]:
        context = []
        if self.page is not None:
            context.append(f"page: {self.page}")
        if self.expected is not None:
            context.append(f"expected: {self.expected}")
        if self.received is not None:
            context.append(f"received: {self.received}")
        return context
