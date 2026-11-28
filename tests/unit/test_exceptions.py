"""The exception hierarchy, its attributes and message sanitising.

Also covers the deprecation helper of the 1.1.1 compatibility layer, the other
user-facing signal the SDK raises.
"""

import json
import linecache
import warnings
from collections.abc import Callable
from typing import Any

import pytest

import aempsconn
from aempsconn._compat import MIGRATION_GUIDE_URL, warn_deprecated
from aempsconn.exceptions import (
    EXCERPT_LIMIT,
    AempsConnError,
    CimaConnectionError,
    CimaTimeoutError,
    ClientClosedError,
    ConfigurationError,
    HTTPStatusError,
    PaginationError,
    QueryValidationError,
    RedirectError,
    ResponseDecodeError,
    ResponseError,
    ResponseTooLargeError,
    ResponseValidationError,
    TransportError,
    UnexpectedContentTypeError,
    _excerpt,
)

HIERARCHY: dict[type[Exception], tuple[type[Exception], ...]] = {
    AempsConnError: (Exception,),
    ConfigurationError: (AempsConnError, ValueError),
    QueryValidationError: (AempsConnError, ValueError),
    ClientClosedError: (AempsConnError,),
    TransportError: (AempsConnError,),
    CimaTimeoutError: (TransportError, AempsConnError),
    CimaConnectionError: (TransportError, AempsConnError),
    ResponseError: (AempsConnError,),
    HTTPStatusError: (ResponseError, AempsConnError),
    UnexpectedContentTypeError: (ResponseError, AempsConnError),
    ResponseTooLargeError: (ResponseError, AempsConnError),
    ResponseDecodeError: (ResponseError, AempsConnError),
    ResponseValidationError: (ResponseError, AempsConnError),
    RedirectError: (ResponseError, AempsConnError),
    PaginationError: (AempsConnError,),
}

PROXY_URL = "http://user:s3cr3t@proxy.example:8080"


@pytest.mark.parametrize("cls", list(HIERARCHY), ids=lambda cls: cls.__name__)
def test_hierarchy(cls: type[Exception]) -> None:
    for parent in HIERARCHY[cls]:
        assert issubclass(cls, parent)


@pytest.mark.parametrize("cls", list(HIERARCHY), ids=lambda cls: cls.__name__)
def test_every_exception_is_exported_from_the_package(cls: type[Exception]) -> None:
    assert getattr(aempsconn, cls.__name__) is cls
    assert cls.__name__ in aempsconn.__all__


def test_branches_are_disjoint() -> None:
    assert not issubclass(TransportError, ResponseError)
    assert not issubclass(ResponseError, TransportError)
    assert not issubclass(PaginationError, (TransportError, ResponseError))
    assert not issubclass(ClientClosedError, ValueError)


def test_query_validation_error_names_parameter_and_accepted_values() -> None:
    err = QueryValidationError("invalid value 9", parameter="sust", accepted="1-5")

    assert isinstance(err, ValueError)
    assert err.parameter == "sust"
    assert err.accepted == "1-5"
    assert str(err) == "invalid value 9 (parameter: sust; accepted: 1-5)"


def test_plain_errors_keep_their_message() -> None:
    assert str(ClientClosedError("the client is closed")) == "the client is closed"
    assert str(ConfigurationError("max_workers must be 1-4")) == "max_workers must be 1-4"
    assert str(QueryValidationError("bad")) == "bad"


def test_transport_error_names_the_operation() -> None:
    err = CimaTimeoutError("read timed out", method="GET", endpoint="medicamentos")

    assert err.method == "GET"
    assert err.endpoint == "medicamentos"
    assert str(err) == "GET medicamentos: read timed out"


def test_operation_errors_without_operation_or_message() -> None:
    assert str(CimaConnectionError("refused")) == "refused"
    assert str(ResponseDecodeError("", method="GET", endpoint="vmpp")) == "GET vmpp"
    assert str(ResponseError("", status_code=500)) == "status: 500"


def test_http_status_error_keeps_a_sanitised_excerpt(
    cima_fixture: Callable[[str], Any],
) -> None:
    body = json.dumps(cima_fixture("error_500_fecha.json"), ensure_ascii=False)
    err = HTTPStatusError(
        "server error",
        method="GET",
        endpoint="registroCambios",
        status_code=500,
        body=body.encode(),
    )

    assert err.status_code == 500
    assert err.body_excerpt == body
    assert str(err) == f"GET registroCambios: server error (status: 500; body: {body})"


def test_http_status_error_without_body() -> None:
    err = HTTPStatusError("not found", method="GET", endpoint="x", status_code=404)

    assert err.body_excerpt == ""
    assert str(err) == "GET x: not found (status: 404)"


def test_http_status_error_truncates_large_bodies() -> None:
    err = HTTPStatusError("bad gateway", status_code=502, body="<html>" + "x" * 10_000)

    assert len(err.body_excerpt) == EXCERPT_LIMIT
    assert err.body_excerpt.endswith("…")
    assert len(str(err)) < 300


def test_unexpected_content_type_error() -> None:
    err = UnexpectedContentTypeError(
        "unexpected content type",
        method="GET",
        endpoint="medicamentos",
        status_code=200,
        expected="application/json",
        received="text/html;charset=UTF-8",
    )

    assert (err.expected, err.received) == ("application/json", "text/html;charset=UTF-8")
    assert str(err) == (
        "GET medicamentos: unexpected content type (status: 200; "
        "expected: application/json; received: text/html;charset=UTF-8)"
    )
    assert str(UnexpectedContentTypeError("missing", expected="text/html")).endswith(
        "(expected: text/html; received: none)"
    )
    assert str(UnexpectedContentTypeError("no JSON", received="text/plain")) == ("no JSON (received: text/plain)")


def test_response_too_large_error() -> None:
    err = ResponseTooLargeError("body too large", method="GET", endpoint="vmpp", limit=1024)

    assert err.limit == 1024
    assert str(err) == "GET vmpp: body too large (limit: 1024 bytes)"
    assert str(ResponseTooLargeError("body too large")) == "body too large"


def test_pagination_error_details_and_cause() -> None:
    cause = HTTPStatusError("server error", status_code=503)
    with pytest.raises(PaginationError) as excinfo:
        raise PaginationError("page 2 failed", page=2, expected=200, received=0) from cause

    err = excinfo.value
    assert (err.page, err.expected, err.received) == (2, 200, 0)
    assert err.__cause__ is cause
    assert str(err) == "page 2 failed (page: 2; expected: 200; received: 0)"
    assert str(PaginationError("", page=3)) == "page: 3"
    assert str(PaginationError("short page", expected=200, received=150)) == (
        "short page (expected: 200; received: 150)"
    )


@pytest.mark.parametrize(
    "build",
    [
        lambda: AempsConnError(f"proxy {PROXY_URL} refused"),
        lambda: CimaConnectionError(f"proxy {PROXY_URL} refused", method="GET", endpoint="a"),
        lambda: QueryValidationError("bad", parameter="url", accepted=PROXY_URL),
        lambda: HTTPStatusError("bad", status_code=502, body=f"via {PROXY_URL}"),
        lambda: RedirectError(f"redirect to {PROXY_URL}/x refused", endpoint="b"),
    ],
)
def test_credentials_never_appear_in_messages(build: Callable[[], AempsConnError]) -> None:
    err = build()

    for text in (str(err), repr(err), *map(str, err.args)):
        assert "s3cr3t" not in text
        assert "user:" not in text
    assert "http://***@proxy.example:8080" in str(err)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (
            b'{"error":"El formato de la fecha no es correcto"}',
            '{"error":"El formato de la fecha no es correcto"}',
        ),
        ("line 1\r\nline 2\tend", "line 1 line 2 end"),
        ("bell\x07 and null\x00 removed\x1b[31m", "bell and null removed[31m"),
        ("  padded \n\n ", "padded"),
        (b"caf\xc3\xa9 \xff", "café �"),
        ("", ""),
    ],
)
def test_excerpt_strips_control_characters(body: bytes | str, expected: str) -> None:
    assert _excerpt(body) == expected


def test_excerpt_truncates_to_the_limit() -> None:
    assert _excerpt("abcdef", limit=4) == "abc…"
    assert _excerpt("abcd", limit=4) == "abcd"
    assert len(_excerpt("y" * 1000)) == EXCERPT_LIMIT == 200


def test_excerpt_rejects_a_non_positive_limit() -> None:
    with pytest.raises(ValueError, match="positive"):
        _excerpt("abc", limit=0)


def _legacy_module_import() -> None:
    warn_deprecated("aempsconn.filter", "`aempsconn.query`")


def test_warn_deprecated_points_at_the_user_code() -> None:
    with pytest.warns(DeprecationWarning, match="deprecated") as record:
        _legacy_module_import()

    assert len(record) == 1
    warning = record[0]
    assert str(warning.message) == (
        "`aempsconn.filter` is deprecated; use `aempsconn.query`. "
        "See https://github.com/fqlenos/aempsconn/blob/main/MIGRATION.md"
    )
    assert MIGRATION_GUIDE_URL == "https://github.com/fqlenos/aempsconn/blob/main/MIGRATION.md"
    assert warning.filename == __file__
    assert linecache.getline(warning.filename, warning.lineno).strip() == "_legacy_module_import()"


def test_warn_deprecated_is_an_error_under_strict_filters() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(DeprecationWarning, match=r"`aempsconn\.objects` is deprecated"):
            warn_deprecated("aempsconn.objects", "aempsconn.models")
