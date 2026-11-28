"""Client configuration: defaults, environment overrides and validation.

Every setting is validated when the client is created and stored in an
immutable :class:`ClientConfig`, so one client can be shared between threads.
"""

from __future__ import annotations

import math
import os
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from urllib.parse import SplitResult, urlsplit, urlunsplit

from .exceptions import ConfigurationError, _redact
from .http.retry import RetryPolicy, _normalise_statuses

__all__ = [
    "DEFAULT_BASE_URL",
    "DEFAULT_DOCUMENTS_URL",
    "DEFAULT_MAX_RESPONSE_BYTES",
    "ENV_BASE_URL",
    "MAX_WORKERS_LIMIT",
    "MIN_RESPONSE_BYTES",
    "ClientConfig",
    "Timeout",
    "redact_url",
    "validate_base_url",
]

DEFAULT_BASE_URL = "https://cima.aemps.es/cima/rest"
"""Official CIMA REST base URL."""

DEFAULT_DOCUMENTS_URL = "https://cima.aemps.es/cima/dochtml"
"""Official base URL of the HTML technical sheets and leaflets."""

ENV_BASE_URL = "AEMPSCONN_CIMA_BASE_URL"
"""Environment variable read at client construction when no base URL is given."""

DEFAULT_MAX_RESPONSE_BYTES = 16 * 1024 * 1024
"""Default limit of a response body (16 MiB)."""

MIN_RESPONSE_BYTES = 1024
"""Smallest accepted response size limit (1 KiB)."""

MAX_WORKERS_LIMIT = 4
"""Largest number of pages that may be requested concurrently."""

_DEFAULT_CONNECT = 5.0
_DEFAULT_READ = 30.0
_DEFAULT_TOTAL = 60.0

_OFFICIAL_REST_PATH = "/cima/rest"
_DOCUMENTS_PATH = "/cima/dochtml"

_RESERVED_HEADERS = frozenset({"accept", "content-type", "host"})
_HEADER_NAME = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
_UNSAFE_URL_CHARS = re.compile(r"[\s\x00-\x1f\x7f\\]")
_NETLOC_END = re.compile(r"[/?#]")


def redact_url(url: str) -> str:
    """Return ``url`` with any user information replaced by ``***``.

    Args:
        url: A URL that may carry credentials (for example a proxy URL).

    Returns:
        The URL without credentials, safe to show in reprs, logs and errors.
    """
    try:
        parts = urlsplit(url)
    except ValueError:
        return _redact(url)
    if "@" not in parts.netloc:
        return _redact(url)
    host = parts.netloc.rpartition("@")[2]
    return urlunsplit(parts._replace(netloc=f"***@{host}"))


def _parse_error(err: ValueError, url: str) -> ValueError:
    """Return a copy of ``err`` that omits the user information of ``url``.

    Some parsing errors repeat the network location of the URL, credentials
    included; the copy is chained instead of ``err``.
    """
    netloc = _NETLOC_END.split(url.partition("://")[2], maxsplit=1)[0]
    userinfo = netloc.rpartition("@")[0]
    message = str(err).replace(f"{userinfo}@", "***@") if userinfo else str(err)
    return ValueError(_redact(message))


def _split_http_url(value: object, name: str) -> SplitResult:
    if not isinstance(value, str):
        raise ConfigurationError(f"{name} must be a string URL")
    text = value.strip()
    if not text:
        raise ConfigurationError(f"{name} must not be empty")
    if _UNSAFE_URL_CHARS.search(text):
        raise ConfigurationError(f"{name} must not contain whitespace, control characters or backslashes")
    failure: ValueError | None = None
    try:
        parts = urlsplit(text)
        port_is_valid = parts.port is None or parts.port > 0
    except ValueError as err:
        failure = _parse_error(err, text)
    # Raised outside the handler, so that the original error is not kept as the context.
    if failure is not None:
        raise ConfigurationError(f"{name} is not a valid URL") from failure
    if parts.scheme.lower() not in {"http", "https"}:
        raise ConfigurationError(f"{name} must use the http or https scheme")
    if "@" in parts.netloc:
        raise ConfigurationError(f"{name} must not contain user information (credentials)")
    if not parts.hostname:
        raise ConfigurationError(f"{name} must include a host")
    if not port_is_valid:
        raise ConfigurationError(f"{name} has an invalid port")
    if "?" in text:
        raise ConfigurationError(f"{name} must not contain a query string")
    if "#" in text:
        raise ConfigurationError(f"{name} must not contain a fragment")
    return parts


def validate_base_url(value: object, name: str = "base_url") -> str:
    """Validate and normalise a base URL.

    Args:
        value: The URL to check.
        name: The setting name used in error messages.

    Returns:
        The URL with a lower-case scheme and host and no trailing slash.

    Raises:
        ConfigurationError: If the URL is not http(s), has user information, a
            query string or a fragment, or is otherwise malformed.
    """
    parts = _split_http_url(value, name)
    host = parts.netloc.rpartition(":")[0] if parts.port is not None else parts.netloc
    netloc = host.lower() + (f":{parts.port}" if parts.port is not None else "")
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), netloc, path, "", ""))


def _derive_documents_url(base_url: str) -> str | None:
    parts = urlsplit(base_url)
    if parts.path != _OFFICIAL_REST_PATH:
        return None
    return urlunsplit((parts.scheme, parts.netloc, _DOCUMENTS_PATH, "", ""))


def _positive_seconds(value: object, name: str) -> float:
    error = ConfigurationError(f"timeout {name} must be a finite number of seconds > 0")
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise error
    try:
        seconds = float(value)
    except OverflowError:
        # An int too large for a float.
        raise error from None
    if not math.isfinite(seconds) or seconds <= 0:
        raise error
    return seconds


@dataclass(frozen=True, slots=True)
class Timeout:
    """Time limits of one request attempt, in seconds.

    Attributes:
        connect: Limit for establishing the connection.
        read: Limit between two bytes received from the server.
        total: Limit for the whole attempt, body download and redirects
            included. Retries get a fresh limit each.
    """

    connect: float = _DEFAULT_CONNECT
    read: float = _DEFAULT_READ
    total: float = _DEFAULT_TOTAL

    def __post_init__(self) -> None:
        """Validate that every limit is a finite number greater than zero.

        Raises:
            ConfigurationError: If a limit is invalid.
        """
        object.__setattr__(self, "connect", _positive_seconds(self.connect, "connect"))
        object.__setattr__(self, "read", _positive_seconds(self.read, "read"))
        object.__setattr__(self, "total", _positive_seconds(self.total, "total"))

    @classmethod
    def coerce(cls, value: float | tuple[float, float] | Timeout | None) -> Timeout:
        """Build a :class:`Timeout` from the forms accepted by the client.

        Args:
            value: ``None`` for the defaults; a :class:`Timeout`; a number ``t``,
                meaning ``Timeout(connect=min(t, 5), read=t, total=2 * t)``; or a
                ``(connect, read)`` tuple, with ``total = 2 * max(connect, read)``.

        Returns:
            The normalised timeout.

        Raises:
            ConfigurationError: If the value has another form or a limit is
                invalid.
        """
        if value is None:
            return cls()
        if isinstance(value, Timeout):
            return value
        if isinstance(value, tuple):
            if len(value) != 2:
                raise ConfigurationError("timeout tuple must be (connect, read)")
            connect = _positive_seconds(value[0], "connect")
            read = _positive_seconds(value[1], "read")
            return cls(connect=connect, read=read, total=2 * max(connect, read))
        seconds = _positive_seconds(value, "value")
        return cls(connect=min(seconds, _DEFAULT_CONNECT), read=seconds, total=2 * seconds)


def _frozen_mapping(value: Mapping[str, str]) -> Mapping[str, str]:
    return MappingProxyType(dict(value))


def _validate_proxies(proxies: object) -> Mapping[str, str] | None:
    if proxies is None:
        return None
    if not isinstance(proxies, Mapping):
        raise ConfigurationError("proxies must be a mapping of scheme to proxy URL")
    checked: dict[str, str] = {}
    for key, url in proxies.items():
        if not isinstance(key, str) or not key:
            raise ConfigurationError("proxy keys must be non-empty strings")
        if not isinstance(url, str):
            raise ConfigurationError(f"the proxy URL for {key!r} must be a string")
        failure: ValueError | None = None
        try:
            parts = urlsplit(url.strip())
            port_is_valid = parts.port is None or parts.port > 0
        except ValueError as err:
            failure = _parse_error(err, url.strip())
        # Raised outside the handler, so that the original error is not kept as the context.
        if failure is not None:
            raise ConfigurationError(f"the proxy URL for {key!r} is not a valid URL") from failure
        if not parts.scheme or not parts.hostname or not port_is_valid:
            raise ConfigurationError(
                f"the proxy URL for {key!r} must include a scheme and a host (for example http://proxy:8080)"
            )
        checked[key] = url.strip()
    return _frozen_mapping(checked)


def _validate_headers(headers: object) -> Mapping[str, str] | None:
    if headers is None:
        return None
    if not isinstance(headers, Mapping):
        raise ConfigurationError("headers must be a mapping of header name to value")
    checked: dict[str, str] = {}
    for name, value in headers.items():
        if not isinstance(name, str) or not _HEADER_NAME.match(name):
            raise ConfigurationError(f"invalid header name: {name!r}")
        if name.lower() in _RESERVED_HEADERS:
            raise ConfigurationError(f"the {name} header is set by the SDK and cannot be changed")
        if not isinstance(value, str) or "\r" in value or "\n" in value or "\x00" in value:
            raise ConfigurationError(f"the value of header {name!r} must be a string without line breaks")
        checked[name] = value
    return _frozen_mapping(checked)


def _validate_verify(verify: object) -> bool | str:
    if isinstance(verify, bool):
        return verify
    if isinstance(verify, str) and verify and Path(verify).exists():
        return verify
    raise ConfigurationError("verify must be True, False or the path of an existing CA bundle")


def _validate_int(value: object, name: str, minimum: int, maximum: int | None = None) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ConfigurationError(f"{name} must be an integer")
    if value < minimum or (maximum is not None and value > maximum):
        bounds = f"between {minimum} and {maximum}" if maximum is not None else f">= {minimum}"
        raise ConfigurationError(f"{name} must be {bounds}")
    return value


def _resolve_retry(
    retry: object,
    status_force_list: Collection[int] | None,
    retries: int | RetryPolicy | None,
) -> RetryPolicy:
    if not isinstance(retry, bool):
        raise ConfigurationError("retry must be True or False")
    legacy_given = retry is False or status_force_list is not None
    if retries is not None:
        if legacy_given:
            raise ConfigurationError(
                "retries cannot be combined with the legacy retry or status_force_list "
                "arguments; pass a RetryPolicy through retries only"
            )
        if isinstance(retries, RetryPolicy):
            return retries
        return RetryPolicy(max_retries=_validate_int(retries, "retries", 0))
    statuses = RetryPolicy().statuses if status_force_list is None else _normalise_statuses(status_force_list)
    return RetryPolicy(max_retries=RetryPolicy().max_retries if retry else 0, statuses=statuses)


def _env_base_url() -> str:
    raw = os.environ.get(ENV_BASE_URL)
    if raw is None or not raw.strip():
        return DEFAULT_BASE_URL
    try:
        return validate_base_url(raw, name=ENV_BASE_URL)
    except ConfigurationError as err:
        raise ConfigurationError(f"{err.message} (from the {ENV_BASE_URL} variable)") from err


def _url_argument(value: object, name: str) -> object:
    # The 1.1.1 client accepted pydantic URL objects; they convert to strings.
    if value is None or isinstance(value, str):
        return value
    module = type(value).__module__
    if module.startswith(("pydantic", "pydantic_core")):
        return str(value)
    raise ConfigurationError(f"{name} must be a string URL")


@dataclass(frozen=True, slots=True, repr=False)
class ClientConfig:
    """Validated, immutable settings of an :class:`~aempsconn.AempsConn` client.

    Build it with :meth:`from_arguments`, which applies the defaults, the
    environment override and the 1.1.1 argument names.

    Attributes:
        base_url: CIMA REST base URL, without a trailing slash.
        documents_url: Base URL of the HTML documents, or ``None`` when it
            cannot be derived from a custom ``base_url``.
        timeout: Time limits of each attempt.
        retry: Retry policy.
        verify: TLS verification: ``True``, ``False`` or a CA bundle path.
        proxies: Proxy URLs by scheme, or ``None``.
        headers: Extra request headers, or ``None``.
        trust_env: Whether proxy and CA bundle environment variables apply.
        max_workers: Pages requested concurrently while iterating (1-4).
        max_response_bytes: Size limit of a response body.
    """

    base_url: str = DEFAULT_BASE_URL
    documents_url: str | None = DEFAULT_DOCUMENTS_URL
    timeout: Timeout = field(default_factory=Timeout)
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    verify: bool | str = True
    proxies: Mapping[str, str] | None = None
    headers: Mapping[str, str] | None = None
    trust_env: bool = True
    max_workers: int = 1
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES

    def __post_init__(self) -> None:
        """Validate every field.

        Raises:
            ConfigurationError: If any value is invalid.
        """
        object.__setattr__(self, "base_url", validate_base_url(self.base_url))
        if self.documents_url is not None:
            documents_url = validate_base_url(self.documents_url, name="documents_url")
            object.__setattr__(self, "documents_url", documents_url)
        if not isinstance(self.timeout, Timeout):
            raise ConfigurationError("timeout must be a Timeout")
        if not isinstance(self.retry, RetryPolicy):
            raise ConfigurationError("retry must be a RetryPolicy")
        object.__setattr__(self, "verify", _validate_verify(self.verify))
        object.__setattr__(self, "proxies", _validate_proxies(self.proxies))
        object.__setattr__(self, "headers", _validate_headers(self.headers))
        if not isinstance(self.trust_env, bool):
            raise ConfigurationError("trust_env must be True or False")
        _validate_int(self.max_workers, "max_workers", 1, MAX_WORKERS_LIMIT)
        _validate_int(self.max_response_bytes, "max_response_bytes", MIN_RESPONSE_BYTES)

    @classmethod
    def from_arguments(
        cls,
        url: str | None = None,
        retry: bool = True,
        status_force_list: Collection[int] | None = None,
        proxies: Mapping[str, str] | None = None,
        *,
        timeout: float | tuple[float, float] | Timeout | None = None,
        retries: int | RetryPolicy | None = None,
        verify: bool | str = True,
        headers: Mapping[str, str] | None = None,
        trust_env: bool = True,
        max_workers: int = 1,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        documents_url: str | None = None,
    ) -> ClientConfig:
        """Build the configuration from the :class:`~aempsconn.AempsConn` arguments.

        The legacy 1.1.1 arguments map as follows: ``url`` is the base URL,
        ``retry=False`` disables retries and ``status_force_list`` replaces the
        retryable statuses. ``retries`` (a count or a :class:`RetryPolicy`)
        cannot be combined with them.

        When ``url`` is not given, the ``AEMPSCONN_CIMA_BASE_URL`` environment
        variable is read, falling back to the official URL. ``documents_url``
        defaults to ``<scheme>://<host>/cima/dochtml`` when the base URL has the
        official ``/cima/rest`` path, and to ``None`` otherwise.

        Returns:
            The validated configuration.

        Raises:
            ConfigurationError: If a value is invalid or the arguments conflict.
        """
        raw_url = _url_argument(url, "url")
        base_url = _env_base_url() if raw_url is None else validate_base_url(raw_url, "url")
        raw_documents = _url_argument(documents_url, "documents_url")
        resolved_documents = (
            _derive_documents_url(base_url)
            if raw_documents is None
            else validate_base_url(raw_documents, "documents_url")
        )
        return cls(
            base_url=base_url,
            documents_url=resolved_documents,
            timeout=Timeout.coerce(timeout),
            retry=_resolve_retry(retry, status_force_list, retries),
            verify=verify,
            proxies=proxies,
            headers=headers,
            trust_env=trust_env,
            max_workers=max_workers,
            max_response_bytes=max_response_bytes,
        )

    def describe(self, *, retry_label: str = "retry") -> str:
        """Return the settings as ``key=value`` pairs, with secrets redacted.

        Proxy URLs lose their credentials and only the names of extra headers
        are shown, because their values may be tokens.

        Args:
            retry_label: The name shown for the retry policy; the client shows
                it as ``retries``, the name of its argument.
        """
        proxies = None if self.proxies is None else {key: redact_url(url) for key, url in self.proxies.items()}
        headers = None if self.headers is None else sorted(self.headers)
        return ", ".join(
            (
                f"base_url={self.base_url!r}",
                f"documents_url={self.documents_url!r}",
                f"timeout={self.timeout!r}",
                f"{retry_label}={self.retry!r}",
                f"verify={self.verify!r}",
                f"proxies={proxies!r}",
                f"headers={headers!r}",
                f"trust_env={self.trust_env!r}",
                f"max_workers={self.max_workers!r}",
                f"max_response_bytes={self.max_response_bytes!r}",
            )
        )

    def __repr__(self) -> str:
        """Return a representation without credentials or header values."""
        return f"ClientConfig({self.describe()})"
