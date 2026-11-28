"""Unit tests for the client configuration: URLs, timeouts, retries and redaction."""

from __future__ import annotations

import traceback
from pathlib import Path
from typing import Any

import pytest
from pydantic import HttpUrl

from aempsconn import AempsConn, ConfigurationError, RetryPolicy, Timeout
from aempsconn.config import (
    DEFAULT_BASE_URL,
    DEFAULT_DOCUMENTS_URL,
    DEFAULT_MAX_RESPONSE_BYTES,
    ENV_BASE_URL,
    ClientConfig,
    redact_url,
    validate_base_url,
)

PROXY = "http://user:secret@proxy:8080"


def test_defaults() -> None:
    config = ClientConfig.from_arguments()
    assert config.base_url == DEFAULT_BASE_URL
    assert config.documents_url == DEFAULT_DOCUMENTS_URL
    assert config.timeout == Timeout(connect=5.0, read=30.0, total=60.0)
    assert config.retry == RetryPolicy()
    assert config.verify is True
    assert config.proxies is None
    assert config.headers is None
    assert config.trust_env is True
    assert config.max_workers == 1
    assert config.max_response_bytes == DEFAULT_MAX_RESPONSE_BYTES == 16 * 1024 * 1024


def test_config_is_frozen() -> None:
    config = ClientConfig()
    with pytest.raises(AttributeError):
        config.base_url = "https://other"  # type: ignore[misc]  # the assignment is under test


# --- base URL -----------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "ftp://cima.aemps.es/cima/rest",
        "file:///etc/passwd",
        "cima.aemps.es/cima/rest",
        "https://u:p@cima.aemps.es/cima/rest",
        "https://u@cima.aemps.es/cima/rest",
        "https://cima.aemps.es/cima/rest?q",
        "https://cima.aemps.es/cima/rest?",
        "https://cima.aemps.es/cima/rest#f",
        "https://cima.aemps.es/cima/rest#",
        "https:///cima/rest",
        "https://cima.aemps.es:0/cima/rest",
        "https://cima.aemps.es:99999/cima/rest",
        "https://cima.aemps.es/ci ma/rest",
        "https://cima.aemps.es/ci\nma/rest",
        "https://cima.aemps.es/cima\x00/rest",
        "https://cima.aemps.es\\@evil/cima",
        "",
        "   ",
    ],
)
def test_invalid_base_urls_are_rejected(url: str) -> None:
    with pytest.raises(ConfigurationError):
        ClientConfig.from_arguments(url)


def test_base_url_must_be_a_string() -> None:
    with pytest.raises(ConfigurationError, match="string URL"):
        ClientConfig.from_arguments(123)  # type: ignore[arg-type]  # wrong type is under test
    with pytest.raises(ConfigurationError, match="string URL"):
        validate_base_url(None)


def test_credentials_are_not_echoed_in_url_errors() -> None:
    with pytest.raises(ConfigurationError) as info:
        ClientConfig.from_arguments("https://admin:hunter2@cima.aemps.es/cima/rest")
    assert "hunter2" not in str(info.value)


# A fullwidth number sign becomes "#" under NFKC normalisation, and the error of
# urlsplit then repeats the whole network location, credentials included.
@pytest.mark.parametrize(
    ("arguments", "cause"),
    [
        pytest.param(
            {"url": "https://admin:hunter2@cima\uff03aemps.es/cima/rest"},
            "netloc '***@cima\uff03aemps.es' contains invalid characters under NFKC normalization",
            id="base-url-with-credentials",
        ),
        pytest.param(
            {"url": "https://cima\uff03aemps.es/cima/rest"},
            "netloc 'cima\uff03aemps.es' contains invalid characters under NFKC normalization",
            id="base-url",
        ),
        pytest.param(
            {"proxies": {"https": "http://user:hunter2@proxy\uff03internal:8080/x@y"}},
            "netloc '***@proxy\uff03internal:8080' contains invalid characters under NFKC normalization",
            id="proxy",
        ),
        pytest.param({"proxies": {"https": "http://user:hunter2@proxy:99999"}}, "Port out of range 0-65535", id="port"),
    ],
)
def test_url_parsing_errors_are_chained_without_credentials(arguments: dict[str, Any], cause: str) -> None:
    with pytest.raises(ConfigurationError, match="is not a valid URL") as info:
        ClientConfig.from_arguments(**arguments)
    error = info.value
    assert type(error.__cause__) is ValueError
    assert str(error.__cause__) == cause
    assert error.__context__ is None
    assert "hunter2" not in "".join(traceback.format_exception(error))


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://cima.aemps.es/cima/rest/", "https://cima.aemps.es/cima/rest"),
        ("https://cima.aemps.es/cima/rest///", "https://cima.aemps.es/cima/rest"),
        ("  https://cima.aemps.es/cima/rest  ", "https://cima.aemps.es/cima/rest"),
        ("HTTPS://CIMA.AEMPS.ES/cima/rest", "https://cima.aemps.es/cima/rest"),
        ("http://localhost:8080/", "http://localhost:8080"),
        ("http://[::1]:8080/cima/rest", "http://[::1]:8080/cima/rest"),
    ],
)
def test_base_url_is_normalised(url: str, expected: str) -> None:
    assert ClientConfig.from_arguments(url).base_url == expected


def test_pydantic_url_objects_from_1_1_1_are_accepted() -> None:
    config = ClientConfig.from_arguments(HttpUrl("https://cima.aemps.es/cima/rest"))  # type: ignore[arg-type]  # 1.1.1 accepted HttpUrl
    assert config.base_url == DEFAULT_BASE_URL


def test_environment_overrides_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_BASE_URL, "https://mirror.example/cima/rest/")
    config = ClientConfig.from_arguments()
    assert config.base_url == "https://mirror.example/cima/rest"
    assert config.documents_url == "https://mirror.example/cima/dochtml"


def test_environment_is_read_at_each_construction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_BASE_URL, "https://one.example/api")
    assert ClientConfig.from_arguments().base_url == "https://one.example/api"
    monkeypatch.setenv(ENV_BASE_URL, "https://two.example/api")
    assert ClientConfig.from_arguments().base_url == "https://two.example/api"


def test_blank_environment_falls_back_to_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_BASE_URL, "  ")
    assert ClientConfig.from_arguments().base_url == DEFAULT_BASE_URL


def test_explicit_url_wins_over_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_BASE_URL, "https://env.example/api")
    assert ClientConfig.from_arguments("https://arg.example/api").base_url == ("https://arg.example/api")


def test_invalid_environment_url_names_the_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_BASE_URL, "ftp://x.example/api")
    with pytest.raises(ConfigurationError, match=ENV_BASE_URL):
        ClientConfig.from_arguments()


def test_documents_url_is_none_for_a_custom_layout() -> None:
    assert ClientConfig.from_arguments("https://mirror.example/api").documents_url is None


def test_documents_url_can_be_given() -> None:
    config = ClientConfig.from_arguments("https://mirror.example/api", documents_url="https://mirror.example/docs/")
    assert config.documents_url == "https://mirror.example/docs"


def test_documents_url_is_validated() -> None:
    with pytest.raises(ConfigurationError, match="documents_url"):
        ClientConfig.from_arguments(documents_url="https://u:p@mirror.example/docs")
    with pytest.raises(ConfigurationError, match="documents_url"):
        ClientConfig(documents_url="ftp://mirror.example/docs")


def test_documents_url_can_be_empty_on_the_dataclass() -> None:
    assert ClientConfig(documents_url=None).documents_url is None


# --- timeout ------------------------------------------------------------------


def test_timeout_defaults() -> None:
    assert Timeout.coerce(None) == Timeout(5.0, 30.0, 60.0)


def test_timeout_instance_is_kept() -> None:
    timeout = Timeout(connect=1, read=2, total=3)
    assert Timeout.coerce(timeout) is timeout
    assert isinstance(timeout.connect, float)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (10, Timeout(connect=5.0, read=10.0, total=20.0)),
        (2.5, Timeout(connect=2.5, read=2.5, total=5.0)),
        ((3, 20), Timeout(connect=3.0, read=20.0, total=40.0)),
        ((12, 4), Timeout(connect=12.0, read=4.0, total=24.0)),
    ],
)
def test_timeout_normalisation(value: Any, expected: Timeout) -> None:
    assert Timeout.coerce(value) == expected


@pytest.mark.parametrize(
    "value",
    [0, -1, float("inf"), float("nan"), True, "5", (1, 2, 3), (1,), (0, 5), (5, "x")],
)
def test_invalid_timeouts_are_rejected(value: Any) -> None:
    with pytest.raises(ConfigurationError):
        Timeout.coerce(value)


def test_invalid_timeout_fields_are_rejected() -> None:
    with pytest.raises(ConfigurationError, match="total"):
        Timeout(total=0)


def test_config_requires_typed_timeout_and_retry() -> None:
    with pytest.raises(ConfigurationError, match="Timeout"):
        ClientConfig(timeout=5)  # type: ignore[arg-type]  # wrong type is under test
    with pytest.raises(ConfigurationError, match="RetryPolicy"):
        ClientConfig(retry=3)  # type: ignore[arg-type]  # wrong type is under test


# --- retries and legacy arguments ---------------------------------------------


def test_legacy_retry_false_disables_retries() -> None:
    config = ClientConfig.from_arguments(retry=False)
    assert config.retry.max_retries == 0
    assert config.retry.statuses == RetryPolicy().statuses


def test_legacy_status_force_list_replaces_the_statuses() -> None:
    config = ClientConfig.from_arguments(status_force_list=[503, 520])
    assert config.retry.statuses == frozenset({503, 520})
    assert config.retry.max_retries == 3


def test_legacy_arguments_combined() -> None:
    config = ClientConfig.from_arguments("https://cima.aemps.es/cima/rest", False, [503], {"https": PROXY})
    assert config.retry == RetryPolicy(max_retries=0, statuses=frozenset({503}))
    assert config.proxies == {"https": PROXY}


def test_invalid_legacy_statuses_are_rejected() -> None:
    with pytest.raises(ConfigurationError):
        ClientConfig.from_arguments(status_force_list=[42])
    with pytest.raises(ConfigurationError):
        ClientConfig.from_arguments(status_force_list=503)  # type: ignore[arg-type]  # wrong type


def test_legacy_retry_must_be_a_bool() -> None:
    with pytest.raises(ConfigurationError, match="retry"):
        ClientConfig.from_arguments(retry="no")  # type: ignore[arg-type]  # wrong type


def test_retries_count() -> None:
    assert ClientConfig.from_arguments(retries=5).retry == RetryPolicy(max_retries=5)
    assert ClientConfig.from_arguments(retries=0).retry.max_attempts == 1


def test_retries_policy() -> None:
    policy = RetryPolicy(max_retries=1, backoff_factor=0.1, max_backoff=2.0)
    assert ClientConfig.from_arguments(retries=policy).retry is policy


@pytest.mark.parametrize("retries", [-1, 11, True, 2.0])
def test_invalid_retries_are_rejected(retries: Any) -> None:
    with pytest.raises(ConfigurationError):
        ClientConfig.from_arguments(retries=retries)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"retry": False, "retries": 2},
        {"retry": False, "retries": RetryPolicy()},
        {"status_force_list": [503], "retries": 2},
        {"status_force_list": [503], "retries": RetryPolicy()},
    ],
)
def test_conflicting_retry_arguments_are_rejected(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ConfigurationError, match="cannot be combined"):
        ClientConfig.from_arguments(**kwargs)


def test_client_rejects_conflicting_arguments() -> None:
    with pytest.raises(ConfigurationError):
        AempsConn(retry=False, retries=3)


# --- other settings -----------------------------------------------------------


@pytest.mark.parametrize("workers", [1, 2, 3, 4])
def test_max_workers_range(workers: int) -> None:
    assert ClientConfig.from_arguments(max_workers=workers).max_workers == workers


@pytest.mark.parametrize("workers", [0, 5, -1, True, 2.0])
def test_max_workers_out_of_range(workers: Any) -> None:
    with pytest.raises(ConfigurationError, match="max_workers"):
        ClientConfig.from_arguments(max_workers=workers)


def test_max_response_bytes() -> None:
    assert ClientConfig.from_arguments(max_response_bytes=1024).max_response_bytes == 1024
    with pytest.raises(ConfigurationError, match="max_response_bytes"):
        ClientConfig.from_arguments(max_response_bytes=1023)


def test_verify_accepts_bools_and_existing_bundles(tmp_path: Path) -> None:
    bundle = tmp_path / "ca.pem"
    bundle.write_text("-----BEGIN CERTIFICATE-----\n")
    assert ClientConfig.from_arguments(verify=False).verify is False
    assert ClientConfig.from_arguments(verify=str(bundle)).verify == str(bundle)


@pytest.mark.parametrize("verify", ["/does/not/exist.pem", "", 1, None])
def test_invalid_verify_is_rejected(verify: Any) -> None:
    with pytest.raises(ConfigurationError, match="verify"):
        ClientConfig.from_arguments(verify=verify)


def test_trust_env_must_be_a_bool() -> None:
    assert ClientConfig.from_arguments(trust_env=False).trust_env is False
    with pytest.raises(ConfigurationError, match="trust_env"):
        ClientConfig.from_arguments(trust_env=1)  # type: ignore[arg-type]  # wrong type


def test_headers_are_copied_and_read_only() -> None:
    source = {"X-Client": "tests"}
    config = ClientConfig.from_arguments(headers=source)
    source["X-Client"] = "changed"
    assert config.headers == {"X-Client": "tests"}
    with pytest.raises(TypeError):
        config.headers["X-Other"] = "x"  # type: ignore[index]  # read-only mapping


@pytest.mark.parametrize(
    "headers",
    [
        {"Accept": "text/html"},
        {"content-type": "text/plain"},
        {"HOST": "evil.example"},
        {"X-Bad": "a\r\nInjected: 1"},
        {"X-Bad": 1},
        {"Bad Name": "x"},
        {"": "x"},
        ["X-Client", "tests"],
    ],
)
def test_invalid_headers_are_rejected(headers: Any) -> None:
    with pytest.raises(ConfigurationError):
        ClientConfig.from_arguments(headers=headers)


def test_proxies_are_validated_and_copied() -> None:
    source = {"https": f" {PROXY} "}
    config = ClientConfig.from_arguments(proxies=source)
    source["https"] = "changed"
    assert config.proxies == {"https": PROXY}


@pytest.mark.parametrize(
    "proxies",
    [
        {"https": "user:secret@proxy:8080"},
        {"https": "http://"},
        {"https": "http://proxy:99999"},
        {"https": 8080},
        {"": "http://proxy:8080"},
        {1: "http://proxy:8080"},
        "http://proxy:8080",
    ],
)
def test_invalid_proxies_are_rejected_without_echoing_secrets(proxies: Any) -> None:
    with pytest.raises(ConfigurationError) as info:
        ClientConfig.from_arguments(proxies=proxies)
    assert "secret" not in str(info.value)


# --- redaction ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (PROXY, "http://***@proxy:8080"),
        ("http://user@proxy:8080", "http://***@proxy:8080"),
        ("http://proxy:8080", "http://proxy:8080"),
        ("http://[::1:8080", "http://[::1:8080"),
        ("socks5://a:b@[::1]:1080", "socks5://***@[::1]:1080"),
    ],
)
def test_redact_url(url: str, expected: str) -> None:
    assert redact_url(url) == expected


def test_repr_redacts_proxies_and_header_values() -> None:
    config = ClientConfig.from_arguments(proxies={"https": PROXY}, headers={"Authorization": "Bearer token-123"})
    text = repr(config)
    assert "secret" not in text
    assert "user" not in text
    assert "token-123" not in text
    assert "http://***@proxy:8080" in text
    assert "Authorization" in text
    assert text.startswith("ClientConfig(base_url='https://cima.aemps.es/cima/rest'")


def test_client_repr_redacts_proxies() -> None:
    client = AempsConn(proxies={"https": PROXY})
    try:
        text = repr(client)
        assert "secret" not in text
        assert "closed=False" in text
        assert "http://***@proxy:8080" in text
    finally:
        client.close()
    assert "closed=True" in repr(client)


def test_client_repr_labels_the_policy_with_the_argument_name() -> None:
    with AempsConn(retries=2) as client:
        text = repr(client)
    assert ", retries=RetryPolicy(max_retries=2," in text
    assert " retry=" not in text
    # The configuration keeps the name of its own field.
    assert ", retry=RetryPolicy(" in repr(client._config)


@pytest.mark.parametrize("digits", [400, 4301, 5000])
def test_huge_integer_timeouts_are_configuration_errors(digits: int) -> None:
    # float() overflows for these values.
    huge = 10 ** (digits - 1)
    for build in (
        lambda: Timeout(connect=5, read=30, total=huge),
        lambda: Timeout.coerce(huge),
        lambda: Timeout.coerce((huge, 1)),
        lambda: AempsConn(timeout=huge),
    ):
        with pytest.raises(ConfigurationError, match="finite number of seconds"):
            build()
