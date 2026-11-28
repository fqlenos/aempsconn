"""Unit tests for the transport helpers (no HTTP)."""

from __future__ import annotations

import ssl
from http.cookiejar import Cookie
from importlib.metadata import PackageNotFoundError
from urllib.request import Request

import pytest

from aempsconn import (
    CimaConnectionError,
    CimaTimeoutError,
    QueryValidationError,
    RedirectError,
    ResponseDecodeError,
    ResponseError,
    TransportError,
    UnexpectedContentTypeError,
)
from aempsconn.config import ClientConfig
from aempsconn.http import deadline as deadline_module
from aempsconn.http import transport as transport_module
from aempsconn.http.deadline import DeadlineAdapter, _Guarded
from aempsconn.http.transport import (
    USER_AGENT,
    Transport,
    TransportResponse,
    _charset,
    _media_type,
    _redirect_allowed,
    _RejectAllCookies,
)


def response(body: bytes, *, status: int = 200, content_type: str | None = None) -> TransportResponse:
    return TransportResponse(
        method="GET",
        endpoint="medicamentos",
        status_code=status,
        content_type=content_type,
        body=body,
    )


def test_user_agent_names_the_package_and_project() -> None:
    assert USER_AGENT.startswith("aempsconn/")
    assert USER_AGENT.endswith(" (+https://github.com/fqlenos/aempsconn)")


@pytest.mark.parametrize(
    ("value", "media"),
    [
        (None, None),
        ("", None),
        (";charset=utf-8", None),
        ("application/json", "application/json"),
        ("Application/JSON;charset=UTF-8", "application/json"),
        (" text/html ; charset=ISO-8859-1", "text/html"),
    ],
)
def test_media_type(value: str | None, media: str | None) -> None:
    assert _media_type(value) == media


@pytest.mark.parametrize(
    ("value", "charset"),
    [
        (None, None),
        ("text/html", None),
        ("text/html; charset=ISO-8859-1", "ISO-8859-1"),
        ('text/plain; format=flowed; Charset="utf-8"', "utf-8"),
        ("text/plain; charset=", None),
    ],
)
def test_charset(value: str | None, charset: str | None) -> None:
    assert _charset(value) == charset


def test_json_body() -> None:
    assert response(b'{"a": [1, 2]}').json() == {"a": [1, 2]}


@pytest.mark.parametrize(("status", "body"), [(204, b""), (200, b""), (200, b"  \r\n"), (204, b"x")])
def test_empty_responses_have_no_payload(status: int, body: bytes) -> None:
    result = response(body, status=status)
    assert result.empty
    assert result.json() is None
    assert result.text() is None


@pytest.mark.parametrize("body", [b"{", b"<html>", b"\xff\xfe\x00", b"[" * 100_000])
def test_malformed_json_raises(body: bytes) -> None:
    with pytest.raises(ResponseDecodeError) as info:
        response(body).json()
    assert info.value.endpoint == "medicamentos"
    assert info.value.status_code == 200


def test_text_uses_the_declared_charset() -> None:
    body = "Ibuprofeno — niños".encode("iso-8859-1", errors="replace")
    text = response(body, content_type="text/plain; charset=ISO-8859-1").text()
    assert text == body.decode("iso-8859-1")


def test_text_defaults_to_utf8() -> None:
    assert response("niños".encode(), content_type="text/html").text() == "niños"


@pytest.mark.parametrize(
    ("body", "content_type"),
    [(b"\xff\xfe\xfa", "text/html"), (b"abc", "text/html; charset=no-such-codec")],
)
def test_undecodable_text_raises(body: bytes, content_type: str) -> None:
    with pytest.raises(ResponseDecodeError):
        response(body, content_type=content_type).text()


@pytest.mark.parametrize(
    ("current", "target", "reason"),
    [
        ("https://cima.aemps.es/a", "https://cima.aemps.es/b", None),
        ("https://cima.aemps.es/a", "https://CIMA.aemps.es/b", None),
        ("http://cima.aemps.es/a", "https://cima.aemps.es/b", None),
        ("https://cima.aemps.es:8443/a", "https://cima.aemps.es:8443/b", None),
        ("https://cima.aemps.es/a", "https://cima.aemps.es:443/b", None),
        ("https://cima.aemps.es/a", "http://cima.aemps.es/b", "https to http"),
        ("https://cima.aemps.es/a", "https://evil.example/b", "another host"),
        ("https://cima.aemps.es/a", "https://cima.aemps.es.evil.example/b", "another host"),
        ("https://cima.aemps.es/a", "ftp://cima.aemps.es/b", "non-HTTP"),
        ("https://cima.aemps.es/a", "https://u:p@cima.aemps.es/b", "credentials"),
        ("https://cima.aemps.es/a", "https://cima.aemps.es:8443/b", "another port"),
        ("http://cima.aemps.es:8080/a", "https://cima.aemps.es/b", "another port"),
    ],
)
def test_redirect_rules(current: str, target: str, reason: str | None) -> None:
    refused = _redirect_allowed(current, target)
    if reason is None:
        assert refused is None
    else:
        assert refused is not None
        assert reason in refused


def _cookie() -> Cookie:
    return Cookie(
        version=0,
        name="JSESSIONID",
        value="abc",
        port=None,
        port_specified=False,
        domain="cima.aemps.es",
        domain_specified=False,
        domain_initial_dot=False,
        path="/",
        path_specified=True,
        secure=True,
        expires=None,
        discard=True,
        comment=None,
        comment_url=None,
        rest={},
    )


def test_cookie_policy_rejects_everything() -> None:
    policy = _RejectAllCookies()
    request = Request("https://cima.aemps.es/cima/rest/medicamentos")
    assert policy.set_ok(_cookie(), request) is False
    assert policy.return_ok(_cookie(), request) is False


def test_proxy_passwords_are_scrubbed_from_messages() -> None:
    config = ClientConfig.from_arguments(
        proxies={"https": "http://user:p%40ss-word@proxy:8080", "http": "http://proxy:3128"}
    )
    transport = Transport(config)
    try:
        assert transport._scrub("failed with p@ss-word and p%40ss-word") == ("failed with *** and ***")
        assert transport._detail(ValueError()) == "ValueError"
        assert transport._detail(ValueError("p@ss-word")) == "ValueError: ***"
    finally:
        transport.close()


def test_transport_session_settings() -> None:
    config = ClientConfig.from_arguments(trust_env=False, verify=False, headers={"X-Client": "tests"}, max_workers=4)
    transport = Transport(config)
    try:
        session = transport._session
        assert session.trust_env is False
        assert session.verify is False
        assert session.headers["User-Agent"] == USER_AGENT
        assert session.headers["X-Client"] == "tests"
        adapter = session.get_adapter("https://cima.aemps.es")
        assert adapter.max_retries.total == 0  # type: ignore[attr-defined]  # HTTPAdapter attribute
        assert isinstance(adapter, DeadlineAdapter)
        # Never below the requests default of 10 connections per host.
        assert adapter.poolmanager.connection_pool_kw["maxsize"] == 10
        assert adapter.poolmanager.connection_from_url("https://cima.aemps.es").pool.maxsize == 10
        assert transport.config is config
        assert transport.closed is False
    finally:
        transport.close()
    assert transport.closed is True


def test_version_falls_back_when_the_package_is_not_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr(transport_module, "version", missing)
    assert transport_module._package_version() == "0.0.0"


def run_failing_attempt(
    monkeypatch: pytest.MonkeyPatch, error: Exception, *, expire: bool
) -> tuple[Exception, list[str]]:
    """Run one attempt whose read fails with ``error``, after the total limit if ``expire``."""
    closed: list[str] = []
    transport = Transport(ClientConfig.from_arguments(retries=0, trust_env=False))

    def interrupted(*args: object) -> None:
        guard = deadline_module._current()
        assert guard is not None
        connection = _Guarded("cima.aemps.es", 443)
        monkeypatch.setattr(connection, "close", lambda: closed.append("closed"))
        guard.attach(connection)
        if expire:
            guard._expire()
        raise error

    monkeypatch.setattr(transport, "_run", interrupted)
    try:
        with pytest.raises((TransportError, ResponseError, ValueError, AttributeError, ssl.SSLError)) as info:
            transport.request("GET", "medicamento", params=[("nregistro", "51347")])
    finally:
        transport.close()
    return info.value, closed


@pytest.mark.parametrize(
    "error",
    [
        ValueError("Read on closed or unwrapped SSL socket."),
        AttributeError("'NoneType' object has no attribute 'read'"),
        ssl.SSLError("record layer failure"),
    ],
)
def test_a_low_level_read_failure_after_the_total_limit_is_a_timeout(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    raised, closed = run_failing_attempt(monkeypatch, error, expire=True)
    assert isinstance(raised, CimaTimeoutError)
    assert str(raised) == "GET medicamento: the total limit of 60s per attempt was exceeded"
    assert raised.__cause__ is error
    # The interrupted connection is closed, never reused.
    assert closed == ["closed"]


@pytest.mark.parametrize(
    "error",
    [ValueError("unexpected"), AttributeError("unexpected"), ssl.SSLError("unexpected")],
)
def test_a_low_level_failure_before_the_total_limit_is_unchanged(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    raised, closed = run_failing_attempt(monkeypatch, error, expire=False)
    assert raised is error
    assert closed == []


def test_an_error_of_the_library_after_the_total_limit_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    error = QueryValidationError("invalid")
    raised, closed = run_failing_attempt(monkeypatch, error, expire=True)
    assert raised is error
    assert closed == []


def response_errors() -> list[Exception]:
    """Errors about a response that an early end of the connection can cause."""
    return [
        RedirectError("redirect to another host refused", method="GET", endpoint="medicamento", status_code=302),
        RedirectError("redirect to an invalid URL refused", method="GET", endpoint="medicamento", status_code=302),
        UnexpectedContentTypeError("unexpected response content type", expected="application/json", received="text"),
        ResponseDecodeError("the response body is not valid JSON"),
        CimaConnectionError("connection failed (RemoteDisconnected)"),
    ]


@pytest.mark.parametrize("error", response_errors(), ids=lambda error: type(error).__name__)
def test_a_response_cut_short_by_the_total_limit_is_a_timeout(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    raised, _ = run_failing_attempt(monkeypatch, error, expire=True)
    assert isinstance(raised, CimaTimeoutError)
    assert str(raised) == "GET medicamento: the total limit of 60s per attempt was exceeded"
    assert raised.__cause__ is error


@pytest.mark.parametrize("error", response_errors(), ids=lambda error: type(error).__name__)
def test_a_response_error_before_the_total_limit_is_unchanged(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    raised, closed = run_failing_attempt(monkeypatch, error, expire=False)
    assert raised is error
    assert closed == []
