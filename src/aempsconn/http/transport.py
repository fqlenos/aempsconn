"""HTTP transport: one pooled session, bounded retries and defensive response reading.

The transport is private. It owns a single :class:`requests.Session` shared by
every resource and thread, and keeps no per-request mutable state: cookies are
rejected, headers are passed per request and the configuration is immutable.
"""

from __future__ import annotations

import json as jsonlib
import logging
import re
import ssl
import threading
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from http.cookiejar import Cookie, DefaultCookiePolicy
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Literal
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import Request, getproxies

import requests
from requests.cookies import RequestsCookieJar
from requests.utils import select_proxy
from urllib3.exceptions import LocationValueError, ReadTimeoutError
from urllib3.util import parse_url

from aempsconn.exceptions import (
    AempsConnError,
    CimaConnectionError,
    CimaTimeoutError,
    ClientClosedError,
    ConfigurationError,
    HTTPStatusError,
    RedirectError,
    ResponseDecodeError,
    ResponseError,
    ResponseTooLargeError,
    TransportError,
    UnexpectedContentTypeError,
    _excerpt,
    _redact,
)

from .deadline import AttemptDeadline, DeadlineAdapter
from .retry import compute_delay, is_retryable_method, is_retryable_status, parse_retry_after

if TYPE_CHECKING:
    from aempsconn.config import ClientConfig

__all__ = [
    "JSON",
    "MAX_REDIRECTS",
    "PACKAGE_VERSION",
    "USER_AGENT",
    "Transport",
    "TransportResponse",
]

logger = logging.getLogger("aempsconn")

JSON = "application/json"
"""Media type of CIMA's JSON responses."""

MAX_REDIRECTS = 3
"""Largest number of redirects followed by one attempt."""

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_METHOD_PRESERVING_REDIRECTS = frozenset({307, 308})
_DEFAULT_PORTS = {"http": 80, "https": 443}
_CHUNK_SIZE = 64 * 1024
_ERROR_BODY_LIMIT = 4 * 1024
_POOL_SIZE = 10
_RETRY_AFTER_SHOWN = 40
# Whitespace around a header value is not part of it; whitespace or a control
# character inside a Location makes it an invalid URL.
_HEADER_WHITESPACE = " \t"
_INVALID_LOCATION_CHARS = re.compile(r"[\s\x00-\x1f\x7f]")
_INVALID_REDIRECT = "redirect to an invalid URL"
_PROXY_HINT = (
    "check the proxy URL (the proxies argument or the HTTP_PROXY/HTTPS_PROXY/ALL_PROXY environment variables; "
    "trust_env=False ignores the environment)"
)


def _package_version() -> str:
    try:
        return version("aempsconn")
    except PackageNotFoundError:
        return "0.0.0"


PACKAGE_VERSION = _package_version()
"""Installed version of the package."""

USER_AGENT = f"aempsconn/{PACKAGE_VERSION} (+https://github.com/fqlenos/aempsconn)"
"""``User-Agent`` header sent with every request."""

# Indirections so that tests can replace the clock and the sleep function.
_sleep: Callable[[float], None] = time.sleep
_monotonic: Callable[[], float] = time.monotonic


def _now() -> float:
    return _monotonic()


def _pause(seconds: float) -> None:
    _sleep(seconds)


class _RejectAllCookies(DefaultCookiePolicy):
    """Cookie policy that never stores or sends a cookie.

    CIMA sets a session cookie that the API does not need; storing it would be
    shared mutable state between threads.
    """

    def set_ok(self, cookie: Cookie, request: Request) -> bool:
        """Refuse to store any cookie."""
        return False

    def return_ok(self, cookie: Cookie, request: Request) -> bool:
        """Refuse to send any cookie."""
        return False


class _RedactedError(Exception):
    """Stands in for a requests error whose text may contain credentials.

    URL parsing errors repeat the URL they could not parse, which may be a proxy
    URL with a password, and other errors may quote a proxy URL. Such an error,
    and every exception chained to it, is replaced as the cause of the SDK error
    by this one, which names its type and keeps its message without credentials.
    """


def _proxy_passwords(proxy: str) -> set[str]:
    """Return the password of ``proxy``, as written and decoded, even when the URL is malformed."""
    authority = proxy.partition("://")[2] if "://" in proxy else proxy
    userinfo, at, _ = authority.rpartition("@")
    password = userinfo.partition(":")[2] if at else ""
    return {password, unquote(password)} if password else set()


class _Session(requests.Session):
    """Session that leaves every redirect to :class:`Transport`.

    Even when it does not follow redirects, :meth:`requests.Session.send`
    prepares the request of the next one (``Response.next``): it reads the whole
    body of the redirect, with no size limit, and parses its ``Location``, where
    a malformed URL raises a bare :class:`ValueError`. The transport checks and
    follows redirects itself, so no target is ever prepared here.
    """

    def get_redirect_target(self, resp: requests.Response) -> str | None:
        """Never name a redirect target: redirects are handled by the transport."""
        return None


def _media_type(content_type: str | None) -> str | None:
    if not content_type:
        return None
    media = content_type.partition(";")[0].strip().lower()
    return media or None


def _charset(content_type: str | None) -> str | None:
    if not content_type:
        return None
    for parameter in content_type.split(";")[1:]:
        name, _, value = parameter.partition("=")
        if name.strip().lower() == "charset":
            return value.strip().strip("\"'") or None
    return None


@dataclass(frozen=True, slots=True)
class TransportResponse:
    """A complete, successful (2xx) response.

    Attributes:
        method: HTTP method of the request.
        endpoint: Endpoint path, relative to the base URL.
        status_code: HTTP status code.
        content_type: The raw ``Content-Type`` header, if any.
        body: The body bytes (at most the configured limit).
    """

    method: str
    endpoint: str
    status_code: int
    content_type: str | None
    body: bytes

    @property
    def empty(self) -> bool:
        """Whether the response carries no content (204 or an empty body)."""
        return self.status_code == 204 or not self.body.strip()

    def json(self) -> object | None:
        """Decode the body as JSON.

        Returns:
            The decoded value, or ``None`` for a 204 or empty response.

        Raises:
            ResponseDecodeError: If the body is not well-formed JSON.
        """
        if self.empty:
            return None
        try:
            decoded: object = jsonlib.loads(self.body)
        except (ValueError, RecursionError) as err:
            raise ResponseDecodeError(
                "the response body is not valid JSON",
                method=self.method,
                endpoint=self.endpoint,
                status_code=self.status_code,
            ) from err
        return decoded

    def text(self) -> str | None:
        """Decode the body as text, using the declared charset or UTF-8.

        Returns:
            The text, or ``None`` for a 204 or empty response.

        Raises:
            ResponseDecodeError: If the body cannot be decoded.
        """
        if self.empty:
            return None
        encoding = _charset(self.content_type) or "utf-8"
        try:
            return self.body.decode(encoding)
        except (LookupError, UnicodeDecodeError) as err:
            raise ResponseDecodeError(
                f"the response body cannot be decoded as {encoding}",
                method=self.method,
                endpoint=self.endpoint,
                status_code=self.status_code,
            ) from err


@dataclass(frozen=True, slots=True)
class _StatusFailure:
    """A non-2xx final response of one attempt, before the retry decision."""

    status_code: int
    body: bytes
    retry_after: str | None

    def error(self, method: str, endpoint: str, attempts: int, *, hint: str | None = None) -> HTTPStatusError:
        message = f"CIMA returned HTTP {self.status_code}"
        if attempts > 1:
            message += f" after {attempts} attempts"
        if hint:
            message += f"; {hint}"
        return HTTPStatusError(
            message,
            method=method,
            endpoint=endpoint,
            status_code=self.status_code,
            body=self.body,
        )


def _effective_port(scheme: str, port: int | None) -> int | None:
    return port if port is not None else _DEFAULT_PORTS.get(scheme)


def _redirect_allowed(current: str, target: str) -> str | None:
    """Return why a redirect from ``current`` to ``target`` is refused, or ``None``.

    Raises:
        ValueError: If ``target`` is not a valid URL, for example a malformed
            IPv6 host or a port that is not a number between 0 and 65535.
    """
    source = urlsplit(current)
    destination = urlsplit(target)
    if destination.scheme not in _DEFAULT_PORTS:
        return "redirect to a non-HTTP URL"
    if source.scheme == "https" and destination.scheme == "http":
        return "redirect from https to http"
    if (source.hostname or "").lower() != (destination.hostname or "").lower():
        return "redirect to another host"
    if "@" in destination.netloc:
        return "redirect to a URL with credentials"
    same_port = _effective_port(source.scheme, source.port) == _effective_port(destination.scheme, destination.port)
    upgraded_default = source.scheme != destination.scheme and source.port is None and destination.port is None
    if not same_port and not upgraded_default:
        return "redirect to another port"
    return None


def _resolve_redirect(base: str, current: str, location: str) -> tuple[str, str | None]:
    """Resolve ``location`` against ``base`` and check the redirect from ``current``.

    Returns:
        The target URL, and why the redirect to it is refused (``None`` when it
        may be followed).

    Raises:
        ValueError: If ``location`` is not a valid URL. The message never
            repeats the header.
    """
    if _INVALID_LOCATION_CHARS.search(location):
        raise ValueError("the Location header contains whitespace or control characters")
    target = urljoin(base, location)
    return target, _redirect_allowed(current, target)


class Transport:
    """Sends requests to CIMA with timeouts, retries and response checks.

    One instance is shared by every resource of a client and is safe to use
    from several threads.

    Args:
        config: The validated client configuration.
    """

    def __init__(self, config: ClientConfig) -> None:
        """Create the pooled session from ``config``."""
        self._config = config
        self._lock = threading.Lock()
        self._closed = False
        self._secrets = self._collect_secrets(config)
        session = _Session()
        adapter = DeadlineAdapter(max_retries=0, pool_maxsize=max(_POOL_SIZE, config.max_workers))
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        session.cookies = RequestsCookieJar(policy=_RejectAllCookies())
        session.trust_env = config.trust_env
        session.verify = config.verify
        session.headers["User-Agent"] = USER_AGENT
        if config.headers:
            session.headers.update(config.headers)
        self._session = session

    @staticmethod
    def _collect_secrets(config: ClientConfig) -> tuple[str, ...]:
        found: set[str] = set()
        for url in (config.proxies or {}).values():
            password = urlsplit(url).password
            if password:
                found.update({password, unquote(password)})
        return tuple(sorted(found, key=len, reverse=True))

    @property
    def config(self) -> ClientConfig:
        """The configuration this transport was built with."""
        return self._config

    @property
    def closed(self) -> bool:
        """Whether :meth:`close` was called."""
        return self._closed

    def close(self) -> None:
        """Release the connection pool. Calling it again has no effect."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._session.close()

    def _scrub(self, text: str) -> str:
        secrets = set(self._secrets)
        if self._config.trust_env:
            # Proxies from the environment are read by requests on every request.
            for proxy in getproxies().values():
                secrets.update(_proxy_passwords(proxy))
        for secret in sorted(secrets, key=len, reverse=True):
            text = text.replace(secret, "***")
        return text

    def _detail(self, err: BaseException) -> str:
        reason = _excerpt(self._scrub(str(err))) if str(err) else ""
        name = type(err).__name__
        return f"{name}: {reason}" if reason else name

    def _base(self, base: Literal["rest", "documents"]) -> str:
        if base == "rest":
            return self._config.base_url
        if self._config.documents_url is None:
            raise ConfigurationError("documents_url is required for HTML documents when a custom base URL is used")
        return self._config.documents_url

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Sequence[tuple[str, str]] | None = None,
        json: object | None = None,
        accept: str = JSON,
        base: Literal["rest", "documents"] = "rest",
        idempotent: bool | None = None,
    ) -> TransportResponse:
        """Send a request and return the successful response.

        Args:
            method: HTTP method.
            path: Endpoint path relative to the base URL, without a leading slash.
            params: Ordered query parameters; repeated keys are allowed.
            json: JSON body, if any.
            accept: Expected media type; sent as ``Accept`` and checked against
                the response ``Content-Type``.
            base: ``"rest"`` for the REST API, ``"documents"`` for the HTML
                documents.
            idempotent: Whether the request may be retried. ``None`` retries
                safe methods only (``GET``).

        Returns:
            The response, whose body may be empty (204).

        Raises:
            ClientClosedError: If the client was closed.
            ConfigurationError: If ``base="documents"`` has no URL configured.
            CimaTimeoutError: If a connect, read or total limit was exceeded.
            CimaConnectionError: On DNS, connection, TLS or proxy failures.
            TransportError: On other request failures.
            HTTPStatusError: If the final status is not 2xx.
            RedirectError: If a redirect is refused.
            ResponseTooLargeError: If the body exceeds the size limit.
            UnexpectedContentTypeError: If the content type is not ``accept``.
            ResponseDecodeError: If the body cannot be decoded.
        """
        if self._closed:
            raise ClientClosedError("the client is closed; create a new AempsConn")
        method = method.upper()
        endpoint = path
        url = f"{self._base(base)}/{path}" if path else self._base(base)
        policy = self._config.retry
        retryable = is_retryable_method(method, idempotent)
        query = list(params) if params is not None else None
        attempt = 0
        while True:
            started = _now()
            logger.debug("%s %s params=%s attempt=%d", method, endpoint, query, attempt + 1)
            can_retry = retryable and attempt < policy.max_retries
            try:
                outcome = self._attempt(method, url, endpoint, query, json, accept, started)
            except (CimaTimeoutError, CimaConnectionError) as err:
                if not can_retry:
                    raise
                delay = compute_delay(attempt, policy) or 0.0
                self._log_retry(method, endpoint, type(err).__name__, delay, attempt)
                _pause(delay)
                attempt += 1
                continue
            logger.debug("%s %s -> %d in %.3fs", method, endpoint, outcome.status_code, _now() - started)
            if isinstance(outcome, TransportResponse):
                return outcome
            if not can_retry or not is_retryable_status(outcome.status_code, policy):
                raise outcome.error(method, endpoint, attempt + 1)
            retry_after = parse_retry_after(outcome.retry_after)
            wait = compute_delay(attempt, policy, retry_after)
            if wait is None:
                raise outcome.error(
                    method,
                    endpoint,
                    attempt + 1,
                    hint=f"Retry-After of {_excerpt(outcome.retry_after or '', _RETRY_AFTER_SHOWN)} exceeds the "
                    f"{policy.max_backoff:g}s limit",
                )
            self._log_retry(method, endpoint, f"HTTP {outcome.status_code}", wait, attempt)
            _pause(wait)
            attempt += 1

    def _log_retry(self, method: str, endpoint: str, reason: str, delay: float, attempt: int) -> None:
        logger.warning(
            "%s %s failed (%s); retrying in %.2fs (attempt %d of %d)",
            method,
            endpoint,
            reason,
            delay,
            attempt + 2,
            self._config.retry.max_attempts,
        )

    def _attempt(
        self,
        method: str,
        url: str,
        endpoint: str,
        params: list[tuple[str, str]] | None,
        json: object | None,
        accept: str,
        started: float,
    ) -> TransportResponse | _StatusFailure:
        """Run one attempt: the request, its redirects and the body download.

        The total limit is enforced on the sockets themselves (see
        :class:`~aempsconn.http.deadline.AttemptDeadline`): when it is reached,
        a slow proxy tunnel, TLS handshake, status line, header or body is
        interrupted and the attempt raises
        :class:`~aempsconn.exceptions.CimaTimeoutError`, even when the
        interrupted read ended early instead of failing.
        """
        deadline = started + self._config.timeout.total
        with AttemptDeadline(deadline, _now) as guard:
            try:
                outcome = self._run(method, url, endpoint, params, json, accept, deadline)
            except (TransportError, ResponseError) as err:
                # A connection aborted by the deadline fails as a broken read,
                # or ends early where the TLS layer reports the end of the
                # connection as an empty read (Python 3.11): the response may
                # then be truncated, for example in a header or the body.
                if guard.expired and not isinstance(err, CimaTimeoutError):
                    raise self._total_exceeded(method, endpoint) from err
                raise
            except (ValueError, AttributeError, ssl.SSLError) as err:
                # A read interrupted by the deadline may also fail below the
                # errors that requests maps, for example in the TLS layer.
                if not guard.expired or isinstance(err, AempsConnError):
                    raise
                guard.close_connections()
                raise self._total_exceeded(method, endpoint) from err
            if guard.expired:
                raise self._total_exceeded(method, endpoint)
            return outcome

    def _run(
        self,
        method: str,
        url: str,
        endpoint: str,
        params: list[tuple[str, str]] | None,
        json: object | None,
        accept: str,
        deadline: float,
    ) -> TransportResponse | _StatusFailure:
        current_url = url
        current_method = method
        current_params = params
        current_json = json
        redirects = 0
        while True:
            response = self._send(
                current_method,
                current_url,
                endpoint,
                current_params,
                current_json,
                accept,
                deadline,
            )
            try:
                # Redirect targets are expected to be ASCII, as CIMA's are. A
                # non-ASCII Location is used as http.client decoded it (latin-1).
                location = (response.headers.get("Location") or "").strip(_HEADER_WHITESPACE)
                if response.status_code not in _REDIRECT_STATUSES or not location:
                    return self._finish(response, method, endpoint, accept, deadline)
                try:
                    target, refused = _resolve_redirect(response.url or current_url, current_url, location)
                except ValueError as err:
                    raise RedirectError(
                        f"{_INVALID_REDIRECT} refused",
                        method=method,
                        endpoint=endpoint,
                        status_code=response.status_code,
                    ) from err
                if refused is None and redirects >= MAX_REDIRECTS:
                    refused = f"more than {MAX_REDIRECTS} redirects"
                if refused is not None:
                    raise RedirectError(
                        f"{refused} refused",
                        method=method,
                        endpoint=endpoint,
                        status_code=response.status_code,
                    )
            finally:
                response.close()
            logger.debug("%s %s redirected (%d)", method, endpoint, response.status_code)
            redirects += 1
            current_url = target
            current_params = None
            if response.status_code not in _METHOD_PRESERVING_REDIRECTS:
                current_method = "GET"
                current_json = None

    def _send(
        self,
        method: str,
        url: str,
        endpoint: str,
        params: list[tuple[str, str]] | None,
        json: object | None,
        accept: str,
        deadline: float,
    ) -> requests.Response:
        remaining = self._remaining(deadline, method, endpoint)
        timeout = self._config.timeout
        try:
            return self._session.request(
                method,
                url,
                params=params,
                json=json,
                headers={"Accept": accept},
                timeout=(min(timeout.connect, remaining), min(timeout.read, remaining)),
                allow_redirects=False,
                stream=True,
                proxies=dict(self._config.proxies) if self._config.proxies else None,
            )
        except requests.RequestException as err:
            failure = err
        # Raised outside the handler, so that an original error that may carry
        # credentials is not kept as the implicit context either.
        raise self._failure(failure, method, endpoint, url)

    def _remaining(self, deadline: float, method: str, endpoint: str) -> float:
        remaining = deadline - _now()
        if remaining <= 0:
            raise self._total_exceeded(method, endpoint)
        return remaining

    def _total_exceeded(self, method: str, endpoint: str) -> CimaTimeoutError:
        return CimaTimeoutError(
            f"the total limit of {self._config.timeout.total:g}s per attempt was exceeded",
            method=method,
            endpoint=endpoint,
        )

    def _failure(self, err: requests.RequestException, method: str, endpoint: str, url: str) -> AempsConnError:
        """Map ``err`` to an SDK error whose cause never carries credentials."""
        proxy = isinstance(err, requests.exceptions.InvalidURL) and self._proxy_is_malformed(url)
        error = self._map_error(err, method, endpoint, proxy=proxy)
        error.__cause__ = self._safe_cause(err, proxy=proxy)
        return error

    def _proxy_is_malformed(self, url: str) -> bool:
        """Whether the proxy that requests selects for ``url`` cannot be parsed."""
        proxies: Mapping[str, str] = self._config.proxies or {}
        if self._session.trust_env:
            # The same merge of the environment that requests does when it sends.
            settings = self._session.merge_environment_settings(url, dict(proxies), True, self._config.verify, None)
            proxies = settings["proxies"]
        proxy = select_proxy(url, proxies)
        if not proxy:
            return False
        try:
            # requests assumes http:// for a proxy URL without a scheme.
            return not parse_url(proxy if "://" in proxy else f"http://{proxy}").host
        except LocationValueError:
            return True

    def _safe_cause(self, err: requests.RequestException, *, proxy: bool) -> BaseException:
        """Return ``err``, or a redacted stand-in when its text may contain credentials."""
        if not isinstance(err, requests.exceptions.InvalidURL):
            text = "".join(traceback.format_exception(err))
            if _redact(self._scrub(text)) == text:
                return err
        message = f"{type(err).__module__}.{self._detail(err)}"
        return _RedactedError(f"{message} (raised for the proxy URL)" if proxy else message)

    def _map_error(
        self, err: requests.RequestException, method: str, endpoint: str, *, proxy: bool = False
    ) -> AempsConnError:
        detail = self._detail(err)
        if isinstance(err, requests.Timeout) or (
            isinstance(err, requests.ConnectionError) and any(isinstance(arg, ReadTimeoutError) for arg in err.args)
        ):
            return CimaTimeoutError(f"request timed out ({detail})", method=method, endpoint=endpoint)
        if isinstance(err, requests.exceptions.ContentDecodingError):
            return ResponseDecodeError(
                f"the response body could not be decompressed ({detail})",
                method=method,
                endpoint=endpoint,
            )
        if isinstance(err, requests.ConnectionError | requests.exceptions.ChunkedEncodingError):
            return CimaConnectionError(f"connection failed ({detail})", method=method, endpoint=endpoint)
        hint = f"; {_PROXY_HINT}" if proxy else ""
        return TransportError(f"request failed ({detail}){hint}", method=method, endpoint=endpoint)

    def _finish(
        self,
        response: requests.Response,
        method: str,
        endpoint: str,
        accept: str,
        deadline: float,
    ) -> TransportResponse | _StatusFailure:
        status = response.status_code
        content_type = response.headers.get("Content-Type")
        if not 200 <= status < 300:
            body = self._read(response, method, endpoint, deadline, _ERROR_BODY_LIMIT, True)
            return _StatusFailure(status, body, response.headers.get("Retry-After"))
        limit = self._config.max_response_bytes
        body = self._read(response, method, endpoint, deadline, limit, False)
        result = TransportResponse(
            method=method,
            endpoint=endpoint,
            status_code=status,
            content_type=content_type,
            body=body,
        )
        if not result.empty and _media_type(content_type) != _media_type(accept):
            raise UnexpectedContentTypeError(
                "unexpected response content type",
                method=method,
                endpoint=endpoint,
                status_code=status,
                expected=_media_type(accept),
                received=content_type,
            )
        return result

    def _read(
        self,
        response: requests.Response,
        method: str,
        endpoint: str,
        deadline: float,
        limit: int,
        truncate: bool,
    ) -> bytes:
        """Stream the body, enforcing the size limit and the total deadline."""
        declared = response.headers.get("Content-Length", "")
        if not truncate and declared.isascii() and declared.isdigit():
            # Compare the digits before converting: int() refuses very long values.
            significant = declared.lstrip("0") or "0"
            if len(significant) > len(str(limit)) or int(significant) > limit:
                raise self._too_large(method, endpoint, response.status_code, limit)
        body = bytearray()
        try:
            for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
                body += chunk
                if len(body) > limit:
                    if truncate:
                        return bytes(body[:limit])
                    raise self._too_large(method, endpoint, response.status_code, limit)
                self._remaining(deadline, method, endpoint)
        except requests.RequestException as err:
            failure = err
        else:
            return bytes(body)
        raise self._failure(failure, method, endpoint, response.url)

    @staticmethod
    def _too_large(method: str, endpoint: str, status: int, limit: int) -> ResponseTooLargeError:
        return ResponseTooLargeError(
            "the response body exceeds the size limit",
            method=method,
            endpoint=endpoint,
            status_code=status,
            limit=limit,
        )
