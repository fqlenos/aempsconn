"""Transport behaviour against mocked HTTP: timeouts, TLS, retries, redirects and limits."""

from __future__ import annotations

import io
import json
import logging
import traceback
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from typing import Any

import pytest
import requests
import responses
from responses import matchers
from tests.conftest import FakeClock
from urllib3.exceptions import ReadTimeoutError

from aempsconn import (
    AempsConn,
    CimaConnectionError,
    CimaTimeoutError,
    ConfigurationError,
    HTTPStatusError,
    PaginationError,
    RedirectError,
    ResponseDecodeError,
    ResponseTooLargeError,
    ResponseValidationError,
    RetryPolicy,
    Timeout,
    TransportError,
    UnexpectedContentTypeError,
)
from aempsconn.http.transport import USER_AGENT, Transport
from aempsconn.query import MaterialFilter, MedicamentoFilter

# Proxy password used to check that credentials never leak into messages or logs.
LEAK_MARKER = "s3cr3t-pw"
PROXY = f"http://user:{LEAK_MARKER}@proxy.internal:8080"
JSON_TYPE = "application/json;charset=UTF-8"


@pytest.fixture
def client() -> Iterator[AempsConn]:
    with AempsConn() as instance:
        yield instance


def transport_of(client: AempsConn) -> Transport:
    return client._transport


def url(base_url: str, path: str) -> str:
    return f"{base_url}/{path}"


# --- scenario 1: timeouts and TLS ---------------------------------------------


def test_timeouts_and_tls_apply_to_every_request(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    # Regression: 1.1.1 sent requests without any timeout.
    mocked.get(url(base_url, "medicamentos"), json={"ok": 1}, content_type=JSON_TYPE)
    for _ in range(3):
        transport_of(client).request("GET", "medicamentos")
    assert len(mocked.calls) == 3
    for call in mocked.calls:
        kwargs = call.request.req_kwargs  # type: ignore[attr-defined]  # set by responses
        assert kwargs["timeout"] == (5.0, 30.0)
        assert kwargs["verify"] is True
        assert kwargs["stream"] is True


def test_custom_timeout_and_ca_bundle(mocked: responses.RequestsMock, base_url: str, tmp_path: Path) -> None:
    bundle = tmp_path / "ca.pem"
    bundle.write_text("-----BEGIN CERTIFICATE-----\n")
    mocked.get(url(base_url, "medicamentos"), json={}, content_type=JSON_TYPE)
    with AempsConn(timeout=Timeout(connect=2, read=7, total=20), verify=str(bundle)) as client:
        transport_of(client).request("GET", "medicamentos")
    kwargs = mocked.calls[0].request.req_kwargs  # type: ignore[attr-defined]  # set by responses
    assert kwargs["timeout"] == (2.0, 7.0)
    assert kwargs["verify"] == str(bundle)


def test_socket_timeouts_never_exceed_the_remaining_total(
    mocked: responses.RequestsMock, base_url: str, fake_clock: FakeClock
) -> None:
    mocked.get(url(base_url, "medicamentos"), json={}, content_type=JSON_TYPE)
    with AempsConn(timeout=Timeout(connect=5, read=30, total=12)) as client:
        fake_clock.tick = 1.0
        transport_of(client).request("GET", "medicamentos")
    kwargs = mocked.calls[0].request.req_kwargs  # type: ignore[attr-defined]  # set by responses
    assert kwargs["timeout"] == (5.0, 11.0)


def test_request_headers(mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(
        url(base_url, "medicamentos"),
        json={},
        content_type=JSON_TYPE,
        match=[matchers.header_matcher({"Accept": "application/json", "User-Agent": USER_AGENT, "X-Client": "tests"})],
    )
    with AempsConn(headers={"X-Client": "tests"}) as client:
        transport_of(client).request("GET", "medicamentos")


def test_query_parameters_keep_order_and_repeated_keys(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.get(url(base_url, "registroCambios"), json={}, content_type=JSON_TYPE)
    params = [("fecha", "01/01/2024"), ("nregistro", "1"), ("nregistro", "2")]
    transport_of(client).request("GET", "registroCambios", params=params)
    assert mocked.calls[0].request.url == (f"{base_url}/registroCambios?fecha=01%2F01%2F2024&nregistro=1&nregistro=2")


def test_cookies_are_never_stored_or_sent(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(
        url(base_url, "medicamentos"),
        json={},
        content_type=JSON_TYPE,
        headers={"Set-Cookie": "JSESSIONID=abc123; Path=/cima"},
    )
    transport_of(client).request("GET", "medicamentos")
    transport_of(client).request("GET", "medicamentos")
    assert "Cookie" not in mocked.calls[1].request.headers
    assert len(transport_of(client)._session.cookies) == 0


PROXY_HINT = (
    "check the proxy URL (the proxies argument or the HTTP_PROXY/HTTPS_PROXY/ALL_PROXY environment variables; "
    "trust_env=False ignores the environment)"
)
PROXY_VARIABLES = ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy")


def use_environment_proxy(monkeypatch: pytest.MonkeyPatch, proxy: str) -> None:
    for name in ("NO_PROXY", "no_proxy", *PROXY_VARIABLES):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HTTPS_PROXY", proxy)
    # A proxy without a password for plain http, whose URL is read but not used.
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.internal:3128")


def assert_no_leak(error: BaseException) -> None:
    """Check every text a caller or a traceback can show, including the chained errors."""
    texts = [str(error), repr(error), repr(error.args), "".join(traceback.format_exception(error))]
    for text in texts:
        assert LEAK_MARKER not in text
    assert error.__context__ is None or error.__suppress_context__


@pytest.mark.parametrize(
    ("proxy", "cause"),
    [
        pytest.param(f"http://user:{LEAK_MARKER}@[::1", "InvalidURL", id="unclosed-ipv6-host"),
        pytest.param(f"http://user:{LEAK_MARKER}@proxy.internal:99999", "InvalidURL", id="port-out-of-range"),
        pytest.param(f"http://user:{LEAK_MARKER}@proxy.internal:abc", "InvalidURL", id="port-not-a-number"),
        pytest.param(f"http://user:{LEAK_MARKER}@[zz]:80", "InvalidURL", id="invalid-ipv6-host"),
        pytest.param(f"socks5://user:{LEAK_MARKER}@[::1", "InvalidURL", id="socks-unclosed-ipv6-host"),
        pytest.param(f"user:{LEAK_MARKER}@proxy.internal:99999", "InvalidProxyURL", id="no-scheme"),
        pytest.param("http://", "InvalidProxyURL", id="no-host"),
    ],
)
def test_a_malformed_proxy_from_the_environment_is_a_transport_error(
    monkeypatch: pytest.MonkeyPatch, no_sleep: list[float], proxy: str, cause: str
) -> None:
    # Proxy variables are read by requests when trust_env is on; a malformed one
    # fails before any connection is made, as an error of the SDK.
    use_environment_proxy(monkeypatch, proxy)
    with AempsConn(trust_env=True) as client, pytest.raises(TransportError) as info:
        client.medicamento.get(nregistro="51347")
    error = info.value
    assert type(error) is TransportError
    assert str(error).startswith("GET medicamento: request failed (")
    assert str(error).endswith(f"; {PROXY_HINT}")
    assert_no_leak(error)
    # The cause names the original error and the proxy, without the original
    # exceptions, whose text may repeat the proxy URL.
    assert error.__cause__ is not None
    assert error.__cause__.__cause__ is None
    assert error.__cause__.__context__ is None
    assert f"requests.exceptions.{cause}: " in str(error.__cause__)
    assert str(error.__cause__).endswith("(raised for the proxy URL)")
    assert no_sleep == []


def test_a_malformed_proxy_argument_is_a_transport_error(no_sleep: list[float]) -> None:
    # The host passes the checks of the client but not those of urllib3.
    proxies = {"https": f"http://user:{LEAK_MARKER}@proxy internal:80"}
    with AempsConn(proxies=proxies, trust_env=False) as client, pytest.raises(TransportError) as info:
        client.medicamento.get(nregistro="51347")
    error = info.value
    assert type(error) is TransportError
    assert str(error).endswith(f"; {PROXY_HINT}")
    assert_no_leak(error)
    assert "requests.exceptions.InvalidURL: " in str(error.__cause__)
    assert str(error.__cause__).endswith("(raised for the proxy URL)")
    assert no_sleep == []


def test_an_invalid_proxy_argument_is_refused_without_leaking() -> None:
    with pytest.raises(ConfigurationError) as info:
        AempsConn(proxies={"https": f"http://user:{LEAK_MARKER}@proxy.internal:99999"})
    assert_no_leak(info.value)


@pytest.mark.parametrize(
    "proxies",
    [None, {"https": PROXY}],
    ids=["without-proxy", "valid-proxy"],
)
def test_an_invalid_url_not_caused_by_the_proxy_has_no_proxy_hint(
    mocked: responses.RequestsMock, base_url: str, proxies: dict[str, str] | None
) -> None:
    raised = requests.exceptions.InvalidURL(f"Failed to parse: {PROXY}")
    mocked.get(url(base_url, "medicamentos"), body=raised)
    with AempsConn(proxies=proxies, trust_env=False) as client, pytest.raises(TransportError) as info:
        transport_of(client).request("GET", "medicamentos")
    error = info.value
    assert (
        str(error) == "GET medicamentos: request failed (InvalidURL: Failed to parse: http://***@proxy.internal:8080)"
    )
    assert_no_leak(error)
    assert str(error.__cause__) == "requests.exceptions.InvalidURL: Failed to parse: http://***@proxy.internal:8080"


def test_proxies_and_trust_env_are_passed(mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(url(base_url, "medicamentos"), json={}, content_type=JSON_TYPE)
    with AempsConn(proxies={"https": PROXY}, trust_env=False) as client:
        transport_of(client).request("GET", "medicamentos")
        assert transport_of(client)._session.trust_env is False
    kwargs = mocked.calls[0].request.req_kwargs  # type: ignore[attr-defined]  # set by responses
    assert kwargs["proxies"]["https"] == PROXY


def test_documents_base(mocked: responses.RequestsMock) -> None:
    mocked.get(
        "https://cima.aemps.es/cima/dochtml/ft/51347/FichaTecnica.html",
        body="<html></html>",
        content_type="text/html; charset=UTF-8",
    )
    with AempsConn() as client:
        result = transport_of(client).request("GET", "ft/51347/FichaTecnica.html", accept="text/html", base="documents")
    assert result.text() == "<html></html>"


def test_documents_base_needs_a_url_for_custom_hosts() -> None:
    with (
        AempsConn("https://mirror.example/api") as client,
        pytest.raises(ConfigurationError, match="documents_url"),
    ):
        transport_of(client).request("GET", "x", base="documents")


def test_empty_path_targets_the_base_url(mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(base_url, json={}, content_type=JSON_TYPE)
    with AempsConn() as client:
        assert transport_of(client).request("GET", "").json() == {}


# --- scenario 2: retries and Retry-After --------------------------------------


def test_retry_after_seconds_is_honoured(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    target = url(base_url, "medicamentos")
    mocked.get(target, status=503, headers={"Retry-After": "2"})
    mocked.get(target, json={"ok": True}, content_type=JSON_TYPE)
    assert transport_of(client).request("GET", "medicamentos").json() == {"ok": True}
    assert no_sleep == [2.0]
    assert len(mocked.calls) == 2


def test_retry_after_http_date_is_honoured(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    target = url(base_url, "medicamentos")
    when = format_datetime(datetime.now(UTC) + timedelta(seconds=6), usegmt=True)
    mocked.get(target, status=429, headers={"Retry-After": when})
    mocked.get(target, json={}, content_type=JSON_TYPE)
    transport_of(client).request("GET", "medicamentos")
    assert len(no_sleep) == 1
    assert 4.0 <= no_sleep[0] <= 6.0


def test_attempts_stop_at_the_maximum(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    mocked.get(
        url(base_url, "medicamentos"),
        status=503,
        body="Service Unavailable",
        headers={"Retry-After": "1"},
    )
    with pytest.raises(HTTPStatusError) as info:
        transport_of(client).request("GET", "medicamentos", params=[("nombre", "x")])
    error = info.value
    assert len(mocked.calls) == 4
    assert no_sleep == [1.0, 1.0, 1.0]
    assert error.status_code == 503
    assert error.method == "GET"
    assert error.endpoint == "medicamentos"
    assert error.body_excerpt == "Service Unavailable"
    assert str(error).startswith("GET medicamentos: CIMA returned HTTP 503 after 4 attempts")
    assert "status: 503" in str(error)


def test_backoff_without_retry_after_uses_jitter(
    mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    mocked.get(url(base_url, "medicamentos"), status=500)
    with (
        AempsConn(retries=RetryPolicy(max_retries=3, backoff_factor=1.0)) as client,
        pytest.raises(HTTPStatusError),
    ):
        transport_of(client).request("GET", "medicamentos")
    assert len(no_sleep) == 3
    for attempt, delay in enumerate(no_sleep):
        assert 0.0 <= delay <= 2.0**attempt


def test_retry_after_above_the_cap_fails_immediately(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    mocked.get(url(base_url, "medicamentos"), status=503, headers={"Retry-After": "120"})
    with pytest.raises(HTTPStatusError) as info:
        transport_of(client).request("GET", "medicamentos")
    assert no_sleep == []
    assert len(mocked.calls) == 1
    assert info.value.status_code == 503
    assert "Retry-After of 120 exceeds the 10s limit" in str(info.value)


@pytest.mark.parametrize("digits", [309, 5000])
def test_huge_retry_after_stops_retrying_with_a_short_message(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float], digits: int
) -> None:
    mocked.get(url(base_url, "medicamentos"), status=503, headers={"Retry-After": "9" * digits})
    with pytest.raises(HTTPStatusError) as info:
        transport_of(client).request("GET", "medicamentos")
    assert no_sleep == []
    assert len(mocked.calls) == 1
    message = str(info.value)
    assert "exceeds the 10s limit" in message
    assert "9" * 40 not in message
    assert len(message) < 200


def test_non_retryable_status_is_not_retried(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    mocked.get(
        url(base_url, "medicamento"),
        status=404,
        body="<html><body><h1>404 Not Found</h1></body></html>",
        content_type="text/html",
    )
    with pytest.raises(HTTPStatusError) as info:
        transport_of(client).request("GET", "medicamento", params=[("cn", "1")])
    assert len(mocked.calls) == 1
    assert no_sleep == []
    assert info.value.status_code == 404
    assert "404 Not Found" in info.value.body_excerpt
    assert "after" not in str(info.value)


def test_legacy_retry_false_disables_retries(
    mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    mocked.get(url(base_url, "medicamentos"), status=503)
    with AempsConn(retry=False) as client, pytest.raises(HTTPStatusError):
        transport_of(client).request("GET", "medicamentos")
    assert len(mocked.calls) == 1


def test_legacy_status_force_list(mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]) -> None:
    target = url(base_url, "medicamentos")
    mocked.get(target, status=520)
    mocked.get(target, json={}, content_type=JSON_TYPE)
    with AempsConn(status_force_list=[520]) as client:
        transport_of(client).request("GET", "medicamentos")
    assert len(mocked.calls) == 2


def test_error_body_excerpt_from_the_cima_fixture(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    cima_fixture: Callable[[str], Any],
    no_sleep: list[float],
) -> None:
    mocked.get(
        url(base_url, "medicamentos"),
        status=500,
        json=cima_fixture("error_500_consulta.json"),
        content_type=JSON_TYPE,
    )
    with pytest.raises(HTTPStatusError) as info:
        transport_of(client).request("GET", "medicamentos")
    assert info.value.body_excerpt == '{"error": "Error al realizar la consulta"}'
    assert "Error al realizar la consulta" in str(info.value)


def test_large_error_bodies_are_truncated(mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(url(base_url, "medicamentos"), status=400, body="E" * 100_000)
    with AempsConn() as client, pytest.raises(HTTPStatusError) as info:
        transport_of(client).request("GET", "medicamentos")
    assert len(info.value.body_excerpt) <= 200
    assert info.value.body_excerpt.endswith("…")


# --- scenario 3: idempotency --------------------------------------------------


def test_non_idempotent_requests_are_not_retried(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    mocked.post(url(base_url, "registroCambios"), status=503)
    with pytest.raises(HTTPStatusError):
        transport_of(client).request("POST", "registroCambios", json={"a": 1})
    assert len(mocked.calls) == 1
    assert no_sleep == []


def test_non_idempotent_requests_are_not_retried_on_connection_errors(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    mocked.post(url(base_url, "registroCambios"), body=requests.ConnectionError("reset"))
    with pytest.raises(CimaConnectionError):
        transport_of(client).request("POST", "registroCambios", json={})
    assert len(mocked.calls) == 1


def test_documented_read_with_post_is_retried(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    body = [{"seccion": "4.1", "texto": "acidez", "contiene": 1}]
    target = url(base_url, "buscarEnFichaTecnica")
    mocked.post(target, status=503, match=[matchers.json_params_matcher(body)])
    mocked.post(target, json={"ok": 1}, content_type=JSON_TYPE, match=[matchers.json_params_matcher(body)])
    result = transport_of(client).request("POST", "buscarEnFichaTecnica", json=body, idempotent=True)
    assert result.json() == {"ok": 1}
    assert len(mocked.calls) == 2
    assert len(no_sleep) == 1


# --- network errors -----------------------------------------------------------


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (requests.ConnectionError("connection refused"), CimaConnectionError),
        (requests.exceptions.SSLError("certificate verify failed"), CimaConnectionError),
        (requests.exceptions.ProxyError("Cannot connect to proxy"), CimaConnectionError),
        (requests.exceptions.ChunkedEncodingError("broken"), CimaConnectionError),
        (requests.ReadTimeout("read timed out"), CimaTimeoutError),
        (requests.ConnectTimeout("connect timed out"), CimaTimeoutError),
        (requests.ConnectionError(ReadTimeoutError(None, "/", "read timed out")), CimaTimeoutError),  # type: ignore[arg-type]  # urllib3 accepts a missing pool
    ],
)
def test_network_errors_map_to_sdk_errors_after_retries(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    no_sleep: list[float],
    raised: Exception,
    expected: type[Exception],
) -> None:
    # Regression: the 1.1.1 error decorator re-raised requests exceptions
    # unchanged, without SDK types or operation context.
    mocked.get(url(base_url, "medicamentos"), body=raised)
    with pytest.raises(expected) as info:
        transport_of(client).request("GET", "medicamentos")
    assert len(mocked.calls) == 4
    assert len(no_sleep) == 3
    assert info.value.__cause__ is raised
    assert str(info.value).startswith("GET medicamentos: ")


def test_connection_error_then_success(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float]
) -> None:
    target = url(base_url, "medicamentos")
    mocked.get(target, body=requests.ConnectionError("reset"))
    mocked.get(target, json=[1], content_type=JSON_TYPE)
    assert transport_of(client).request("GET", "medicamentos").json() == [1]
    assert len(no_sleep) == 1


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (requests.exceptions.ContentDecodingError("bad gzip"), ResponseDecodeError),
        (requests.exceptions.InvalidHeader("bad header"), TransportError),
    ],
)
def test_other_request_errors_are_not_retried(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    no_sleep: list[float],
    raised: Exception,
    expected: type[Exception],
) -> None:
    mocked.get(url(base_url, "medicamentos"), body=raised)
    with pytest.raises(expected):
        transport_of(client).request("GET", "medicamentos")
    assert len(mocked.calls) == 1
    assert no_sleep == []


# --- scenario 5: secrets never leak -------------------------------------------


def test_proxy_password_never_appears_in_messages_or_logs(
    mocked: responses.RequestsMock,
    base_url: str,
    no_sleep: list[float],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="aempsconn")
    mocked.get(
        url(base_url, "medicamentos"),
        body=requests.exceptions.ProxyError(f"Unable to connect to proxy {PROXY} (password {LEAK_MARKER})"),
    )
    with AempsConn(proxies={"https": PROXY}) as client:
        with pytest.raises(CimaConnectionError) as info:
            client.medicamentos.get(nombre="x").first_page()
        text = repr(client)
    transport_error = info.value
    # The third-party exception quotes the proxy URL, so a redacted copy is chained instead.
    assert not isinstance(transport_error.__cause__, requests.exceptions.ProxyError)
    assert str(transport_error.__cause__).startswith("requests.exceptions.ProxyError: Unable to connect to proxy")
    assert_no_leak(transport_error)
    messages = [str(info.value), str(transport_error), transport_error.message, text]
    messages += [caplog.text, *(record.getMessage() for record in caplog.records)]
    assert caplog.records
    for message in messages:
        assert LEAK_MARKER not in message
    assert "proxy.internal" not in caplog.text
    assert any(record.levelno == logging.WARNING for record in caplog.records)


def test_logs_never_contain_headers(
    mocked: responses.RequestsMock, base_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="aempsconn")
    mocked.get(url(base_url, "medicamentos"), json={}, content_type=JSON_TYPE)
    with AempsConn(headers={"Authorization": "Bearer top-secret"}) as client:
        transport_of(client).request("GET", "medicamentos", params=[("nombre", "ibuprofeno")])
    assert "top-secret" not in caplog.text
    assert "Authorization" not in caplog.text
    assert "GET medicamentos params=[('nombre', 'ibuprofeno')] attempt=1" in caplog.text
    assert "GET medicamentos -> 200 in" in caplog.text


def test_library_logger_has_a_null_handler() -> None:
    handlers = logging.getLogger("aempsconn").handlers
    assert any(isinstance(handler, logging.NullHandler) for handler in handlers)


# --- redirects ----------------------------------------------------------------


def test_same_host_redirect_is_followed(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(
        url(base_url, "medicamentos"),
        status=302,
        headers={"Location": "/cima/rest/v2/medicamentos?nombre=x"},
    )
    mocked.get(url(base_url, "v2/medicamentos"), json={"ok": 1}, content_type=JSON_TYPE)
    result = transport_of(client).request("GET", "medicamentos", params=[("nombre", "x")])
    assert result.json() == {"ok": 1}
    assert mocked.calls[1].request.url == f"{base_url}/v2/medicamentos?nombre=x"


def test_see_other_turns_post_into_get(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.post(url(base_url, "a"), status=303, headers={"Location": f"{base_url}/b"})
    mocked.get(url(base_url, "b"), json={}, content_type=JSON_TYPE)
    transport_of(client).request("POST", "a", json={"x": 1}, idempotent=True)
    assert mocked.calls[1].request.method == "GET"
    assert mocked.calls[1].request.body is None


def test_temporary_redirect_keeps_method_and_body(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.post(url(base_url, "a"), status=307, headers={"Location": f"{base_url}/b"})
    mocked.post(
        url(base_url, "b"),
        json={},
        content_type=JSON_TYPE,
        match=[matchers.json_params_matcher({"x": 1})],
    )
    transport_of(client).request("POST", "a", json={"x": 1}, idempotent=True)
    assert mocked.calls[1].request.method == "POST"


def test_http_to_https_upgrade_on_the_same_host(mocked: responses.RequestsMock) -> None:
    mocked.get("http://cima.example/api/x", status=301, headers={"Location": "https://cima.example/api/x"})
    mocked.get("https://cima.example/api/x", json={}, content_type=JSON_TYPE)
    with AempsConn("http://cima.example/api") as client:
        transport_of(client).request("GET", "x")
    assert len(mocked.calls) == 2


@pytest.mark.parametrize(
    ("location", "reason"),
    [
        ("https://evil.example/cima/rest/medicamentos", "another host"),
        ("http://cima.aemps.es/cima/rest/medicamentos", "https to http"),
        ("https://cima.aemps.es:8443/cima/rest/medicamentos", "another port"),
    ],
)
def test_unsafe_redirects_are_refused(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    no_sleep: list[float],
    location: str,
    reason: str,
) -> None:
    mocked.get(url(base_url, "medicamentos"), status=302, headers={"Location": location})
    with pytest.raises(RedirectError) as info:
        transport_of(client).request("GET", "medicamentos")
    assert reason in str(info.value)
    assert info.value.status_code == 302
    assert len(mocked.calls) == 1
    assert no_sleep == []


def test_redirect_chains_are_bounded(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    for hop in range(4):
        mocked.get(url(base_url, f"r{hop}"), status=302, headers={"Location": f"r{hop + 1}"})
    with pytest.raises(RedirectError, match="more than 3 redirects"):
        transport_of(client).request("GET", "r0")
    assert len(mocked.calls) == 4


def test_redirect_without_location_is_a_status_error(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.get(url(base_url, "medicamentos"), status=302)
    with pytest.raises(HTTPStatusError) as info:
        transport_of(client).request("GET", "medicamentos")
    assert info.value.status_code == 302


@pytest.mark.parametrize("location", ["", "   ", " \t "], ids=["empty", "spaces", "spaces-and-tab"])
def test_redirect_with_an_empty_location_is_a_status_error(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, location: str
) -> None:
    # Whitespace around a header value is not part of it: nothing is left to follow.
    mocked.get(url(base_url, "medicamentos"), status=302, headers={"Location": location})
    with pytest.raises(HTTPStatusError) as info:
        transport_of(client).request("GET", "medicamentos")
    assert str(info.value) == "GET medicamentos: CIMA returned HTTP 302 (status: 302)"
    assert len(mocked.calls) == 1


def test_whitespace_around_a_location_is_ignored(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.get(url(base_url, "medicamentos"), status=302, headers={"Location": " \t/cima/rest/v2/medicamentos\t "})
    mocked.get(url(base_url, "v2/medicamentos"), json={"ok": 1}, content_type=JSON_TYPE)
    assert transport_of(client).request("GET", "medicamentos").json() == {"ok": 1}
    assert mocked.calls[1].request.url == f"{base_url}/v2/medicamentos"


# Python's own messages for a URL it cannot parse may change between versions:
# only the type of the cause is checked for them.
UNPARSABLE = None
UNSAFE = "the Location header contains whitespace or control characters"


@pytest.mark.parametrize(
    ("location", "cause"),
    [
        pytest.param("https://[::1/cima/rest/medicamentos", UNPARSABLE, id="unclosed-ipv6-host"),
        pytest.param("https://cima.aemps.es:99999/cima/rest/x", UNPARSABLE, id="port-out-of-range"),
        pytest.param("https://cima.aemps.es:abc/cima/rest/x", UNPARSABLE, id="port-not-a-number"),
        pytest.param(f"https://user:{LEAK_MARKER}@[::1/x", UNPARSABLE, id="credentials-ipv6"),
        pytest.param("/cima/rest/a b", UNSAFE, id="inner-space"),
        pytest.param("/cima/rest/a\x00b", UNSAFE, id="nul"),
        pytest.param("\x01https://evil.example/x", UNSAFE, id="leading-control"),
        pytest.param("https://evil.example/\r\nX-Injected: 1", UNSAFE, id="line-break"),
        pytest.param("https://cima.aemps.es/x\x7f", UNSAFE, id="delete"),
        pytest.param("https://evil\u2003.example/x", UNSAFE, id="unicode-space"),
    ],
)
def test_redirect_to_an_invalid_url_is_refused(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    no_sleep: list[float],
    location: str,
    cause: str | None,
) -> None:
    mocked.get(url(base_url, "medicamentos"), status=302, headers={"Location": location})
    with pytest.raises(RedirectError) as info:
        transport_of(client).request("GET", "medicamentos")
    error = info.value
    assert str(error) == "GET medicamentos: redirect to an invalid URL refused (status: 302)"
    assert (error.method, error.endpoint, error.status_code) == ("GET", "medicamentos", 302)
    assert isinstance(error.__cause__, ValueError)
    assert not isinstance(error.__cause__, RedirectError)
    if cause is not None:
        assert str(error.__cause__) == cause
    assert LEAK_MARKER not in str(error.__cause__)
    assert LEAK_MARKER not in repr(error.args)
    assert len(mocked.calls) == 1
    assert no_sleep == []


@pytest.mark.parametrize("refused", [False, True], ids=["followed", "refused"])
def test_the_body_of_a_redirect_is_never_read(mocked: responses.RequestsMock, base_url: str, refused: bool) -> None:
    class Counting(io.RawIOBase):
        """A redirect body far beyond the size limit, which counts what is read of it."""

        def __init__(self) -> None:
            self.served = 0

        def readable(self) -> bool:
            return True

        def readinto(self, buffer: Any) -> int:
            size = min(len(buffer), 4 * 1024 * 1024 - self.served)
            buffer[:size] = b" " * size
            self.served += size
            return size

    body = Counting()
    location = "https://evil.example/x" if refused else f"{base_url}/v2/medicamentos"
    mocked.get(
        url(base_url, "medicamentos"),
        status=302,
        headers={"Location": location},
        body=io.BufferedReader(body),
    )
    if not refused:
        mocked.get(url(base_url, "v2/medicamentos"), json={"ok": 1}, content_type=JSON_TYPE)
    with AempsConn(max_response_bytes=1024) as client:
        if refused:
            with pytest.raises(RedirectError, match="another host"):
                transport_of(client).request("GET", "medicamentos")
        else:
            assert transport_of(client).request("GET", "medicamentos").json() == {"ok": 1}
    assert body.served == 0


# --- response checks ----------------------------------------------------------


def test_oversized_streamed_body_is_rejected(mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(url(base_url, "medicamentos"), body=b"[" + b"1," * 1_000 + b"1]", content_type=JSON_TYPE)
    with (
        AempsConn(max_response_bytes=1024) as client,
        pytest.raises(ResponseTooLargeError) as info,
    ):
        transport_of(client).request("GET", "medicamentos")
    assert info.value.limit == 1024
    assert "limit: 1024 bytes" in str(info.value)


def test_oversized_declared_length_is_rejected_before_reading(mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(
        url(base_url, "medicamentos"),
        body=b"{}",
        content_type=JSON_TYPE,
        headers={"Content-Length": "99999999"},
    )
    with AempsConn() as client, pytest.raises(ResponseTooLargeError):
        transport_of(client).request("GET", "medicamentos")


@pytest.mark.parametrize("digits", [4301, 5000])
def test_huge_declared_length_is_too_large_not_a_crash(
    mocked: responses.RequestsMock, base_url: str, digits: int
) -> None:
    mocked.get(url(base_url, "medicamentos"), body=b"{}", headers={"Content-Length": "9" * digits})
    with AempsConn() as client, pytest.raises(ResponseTooLargeError):
        transport_of(client).request("GET", "medicamentos")


@pytest.mark.parametrize("digits", [4301, 5000])
def test_huge_numbers_in_a_json_body_are_decode_errors(
    mocked: responses.RequestsMock, base_url: str, digits: int
) -> None:
    body = '{"totalFilas": %s, "pagina": 1, "tamanioPagina": 200, "resultados": []}' % ("9" * digits)
    mocked.get(url(base_url, "medicamentos"), body=body, content_type="application/json")
    with AempsConn() as client, pytest.raises(ResponseDecodeError):
        client.medicamentos.get(nombre="x").first_page()


def test_huge_numbers_on_a_later_page_are_pagination_errors(mocked: responses.RequestsMock, base_url: str) -> None:
    results = [{"nregistro": str(number), "nombre": "x"} for number in range(200)]
    mocked.get(
        url(base_url, "medicamentos"),
        match=[matchers.query_param_matcher({"nombre": "x", "pagina": "1"})],
        json={"totalFilas": 201, "pagina": 1, "tamanioPagina": 200, "resultados": results},
    )
    mocked.get(
        url(base_url, "medicamentos"),
        match=[matchers.query_param_matcher({"nombre": "x", "pagina": "2"})],
        body='{"totalFilas": %s, "pagina": 2, "tamanioPagina": 200, "resultados": []}' % ("9" * 5000),
        content_type="application/json",
    )
    with AempsConn() as client, pytest.raises(PaginationError) as info:
        list(client.medicamentos.get(nombre="x"))
    assert info.value.page == 2
    assert isinstance(info.value.__cause__, ResponseDecodeError)


def test_body_at_the_limit_is_accepted(mocked: responses.RequestsMock, base_url: str) -> None:
    body = b'"' + b"a" * 1022 + b'"'
    mocked.get(url(base_url, "medicamentos"), body=body, content_type=JSON_TYPE)
    with AempsConn(max_response_bytes=1024) as client:
        assert transport_of(client).request("GET", "medicamentos").json() == "a" * 1022


@pytest.mark.parametrize("content_type", ["text/html", "text/plain;charset=UTF-8", None])
def test_unexpected_content_type_is_rejected(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, content_type: str | None
) -> None:
    mocked.add(
        responses.Response(
            "GET",
            url(base_url, "medicamentos"),
            body=b"<html></html>",
            content_type=content_type,
        )
    )
    with pytest.raises(UnexpectedContentTypeError) as info:
        transport_of(client).request("GET", "medicamentos")
    assert info.value.expected == "application/json"
    assert info.value.received == content_type


def test_content_type_follows_the_accept_header(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.get(
        url(base_url, "docSegmentado/contenido/1"),
        body="4.1 Indicaciones",
        content_type="text/plain;charset=UTF-8",
        match=[matchers.header_matcher({"Accept": "text/plain"})],
    )
    result = transport_of(client).request("GET", "docSegmentado/contenido/1", accept="text/plain")
    assert result.text() == "4.1 Indicaciones"


def test_malformed_json_is_rejected(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(url(base_url, "medicamentos"), body='{"totalFilas": 1,', content_type=JSON_TYPE)
    response = transport_of(client).request("GET", "medicamentos")
    with pytest.raises(ResponseDecodeError) as info:
        response.json()
    assert isinstance(info.value.__cause__, json.JSONDecodeError)
    assert str(info.value).startswith("GET medicamentos: the response body is not valid JSON")


def test_no_content_has_no_payload(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(url(base_url, "medicamento"), status=204)
    response = transport_of(client).request("GET", "medicamento", params=[("cn", "0")])
    assert response.status_code == 204
    assert response.json() is None


# --- deadline and retry budget (SC-004) ---------------------------------------


def test_body_streaming_past_the_total_deadline_times_out(
    mocked: responses.RequestsMock, base_url: str, fake_clock: FakeClock
) -> None:
    # Ten 64 KiB chunks; every clock reading advances 10 s, so the 60 s total
    # per attempt runs out while the body is still streaming.
    mocked.get(url(base_url, "medicamentos"), body=b"1" * (640 * 1024), content_type=JSON_TYPE)
    with AempsConn(retries=0) as client:
        fake_clock.tick = 10.0
        with pytest.raises(CimaTimeoutError) as info:
            transport_of(client).request("GET", "medicamentos")
    assert "total limit of 60s per attempt was exceeded" in str(info.value)
    assert fake_clock.sleeps == []


def test_retry_budget_is_bounded_with_timeouts(
    mocked: responses.RequestsMock, base_url: str, fake_clock: FakeClock
) -> None:
    mocked.get(url(base_url, "medicamentos"), body=b"1" * (640 * 1024), content_type=JSON_TYPE)
    with AempsConn() as client:
        fake_clock.tick = 10.0
        start = fake_clock.now
        with pytest.raises(CimaTimeoutError):
            transport_of(client).request("GET", "medicamentos")
        elapsed = fake_clock.now - start
    assert len(mocked.calls) == 4
    assert len(fake_clock.sleeps) == 3
    assert all(delay <= 10.0 for delay in fake_clock.sleeps)
    # 4 attempts x 60 s + 3 x 10 s of backoff, plus one clock tick per attempt
    # that the fake clock adds while starting the attempt.
    assert elapsed <= 4 * 60 + 3 * 10 + 4 * fake_clock.tick


def test_retry_budget_is_bounded_with_retry_after(
    mocked: responses.RequestsMock, base_url: str, fake_clock: FakeClock
) -> None:
    mocked.get(url(base_url, "medicamentos"), status=503, headers={"Retry-After": "10"})
    with AempsConn() as client:
        start = fake_clock.now
        with pytest.raises(HTTPStatusError):
            transport_of(client).request("GET", "medicamentos")
        elapsed = fake_clock.now - start
    assert fake_clock.sleeps == [10.0, 10.0, 10.0]
    assert elapsed == 30.0
    assert elapsed <= 4 * 60 + 3 * 10


# --- failures while the body streams ------------------------------------------


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (requests.exceptions.ChunkedEncodingError("connection dropped"), CimaConnectionError),
        (
            requests.ConnectionError(ReadTimeoutError(None, "/", "read timed out")),  # type: ignore[arg-type]  # urllib3 accepts a missing pool
            CimaTimeoutError,
        ),
    ],
)
def test_failures_while_streaming_the_body_are_mapped_and_retried(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    no_sleep: list[float],
    monkeypatch: pytest.MonkeyPatch,
    raised: Exception,
    expected: type[Exception],
) -> None:
    def broken_stream(response: requests.Response, chunk_size: int = 1) -> Iterator[bytes]:
        yield b'{"totalFilas"'
        raise raised

    monkeypatch.setattr(requests.Response, "iter_content", broken_stream)
    mocked.get(url(base_url, "medicamentos"), json={}, content_type=JSON_TYPE)
    with pytest.raises(expected) as info:
        transport_of(client).request("GET", "medicamentos")
    assert info.value.__cause__ is raised
    assert len(mocked.calls) == 4


# --- resource helpers on the transport ----------------------------------------


def test_text_helper_returns_the_decoded_body(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(
        "https://cima.aemps.es/cima/dochtml/p/51347/Prospecto.html",
        body="<p>Prospecto</p>",
        content_type="text/html;charset=UTF-8",
    )
    text = client.medicamentos._get_text("p/51347/Prospecto.html", accept="text/html", base="documents")
    assert text == "<p>Prospecto</p>"


@pytest.mark.parametrize(
    ("status", "body"),
    [(204, None), (200, "[]")],
)
def test_item_lookups_without_a_result_yield_nothing(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    status: int,
    body: str | None,
) -> None:
    mocked.get(
        url(base_url, "materiales"),
        status=status,
        body=body or "",
        content_type=JSON_TYPE,
        match=[matchers.query_param_matcher({"nregistro": "62121"})],
    )
    found = list(client.materiales.get(MaterialFilter().nregistro.equals("62121")))
    assert found == []
    assert len(mocked.calls) == 1


def test_item_lookup_with_an_invalid_payload_raises(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.get(url(base_url, "medicamento"), json=["not", "an", "object"], content_type=JSON_TYPE)
    with pytest.raises(ResponseValidationError) as info:
        list(client.medicamento.get(MedicamentoFilter().cn.equals("1")))
    assert info.value.endpoint == "medicamento"
    assert isinstance(info.value.__cause__, TypeError)
