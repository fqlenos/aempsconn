"""Shared fixtures: recorded CIMA responses, mocked HTTP and pagination envelopes."""

from __future__ import annotations

import json
from collections.abc import Callable, Generator, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import responses
from requests import PreparedRequest

from aempsconn import AempsConn
from aempsconn.http import transport

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "cima"
CIMA_BASE_URL = "https://cima.aemps.es/cima/rest"
BASE_URL_ENV = "AEMPSCONN_CIMA_BASE_URL"

_CALL_PASSED = pytest.StashKey[bool]()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Remember whether the test body passed, so teardown checks run only then."""
    report = yield
    if report.when == "call":
        item.stash[_CALL_PASSED] = report.passed
    return report


def load_cima_fixture(name: str) -> Any:
    """Load a recorded CIMA response from ``tests/fixtures/cima``.

    ``.json`` files are returned decoded; any other file is returned as the raw
    bytes that CIMA served.
    """
    if Path(name).name != name:
        raise ValueError(f"fixture names are plain file names: {name!r}")
    path = FIXTURES_DIR / name
    data = path.read_bytes()
    if path.suffix == ".json":
        return json.loads(data)
    return data


def build_page(items: Iterable[Any], total: int, page: int, size: int = 200) -> dict[str, Any]:
    """Build a CIMA pagination envelope around ``items``."""
    return {
        "totalFilas": total,
        "pagina": page,
        "tamanioPagina": size,
        "resultados": list(items),
    }


@pytest.fixture(autouse=True)
def _isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the developer's environment from redirecting the client."""
    monkeypatch.delenv(BASE_URL_ENV, raising=False)


@pytest.fixture
def cima_fixture() -> Callable[[str], Any]:
    """Return a loader for recorded CIMA responses (see ``load_cima_fixture``)."""
    return load_cima_fixture


@pytest.fixture
def base_url() -> str:
    """Return the official CIMA REST base URL used by the client by default."""
    return CIMA_BASE_URL


@pytest.fixture
def make_page() -> Callable[..., dict[str, Any]]:
    """Return a builder of pagination envelopes: ``make_page(items, total, page, size=200)``."""
    return build_page


@pytest.fixture
def mocked(request: pytest.FixtureRequest) -> Iterator[responses.RequestsMock]:
    """Activate a ``responses`` mock; unmatched requests raise ``ConnectionError``.

    When the test body passes, every registered response must have been
    requested at least once.
    """
    mock = responses.RequestsMock(assert_all_requests_are_fired=True)
    mock.start()
    try:
        yield mock
    finally:
        try:
            mock.stop(allow_assert=request.node.stash.get(_CALL_PASSED, False))
        finally:
            mock.reset()


@pytest.fixture
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Replace the transport's sleep function with a recorder of the delays."""
    delays: list[float] = []

    def _record(seconds: float) -> None:
        delays.append(seconds)

    monkeypatch.setattr(transport, "_sleep", _record)
    return delays


@dataclass
class FakeClock:
    """A monotonic clock that only moves when told to.

    ``tick`` is added on every reading, which simulates time passing while the
    transport works (for example between body chunks). ``sleep`` advances the
    clock and records the delay instead of waiting.
    """

    now: float = 0.0
    tick: float = 0.0
    sleeps: list[float] = field(default_factory=list)

    def monotonic(self) -> float:
        self.now += self.tick
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def fake_clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    """Replace the transport's clock and sleep function with a :class:`FakeClock`."""
    clock = FakeClock()
    monkeypatch.setattr(transport, "_monotonic", clock.monotonic)
    monkeypatch.setattr(transport, "_sleep", clock.sleep)
    return clock


@pytest.fixture
def client() -> Iterator[AempsConn]:
    """Return a default client, closed after the test."""
    with AempsConn() as instance:
        yield instance


@pytest.fixture
def sent_requests(mocked: responses.RequestsMock) -> Callable[[], list[PreparedRequest]]:
    """Return a function listing the requests sent so far, in order."""

    def requests_sent() -> list[PreparedRequest]:
        found: list[PreparedRequest] = []
        for call in mocked.calls:
            request = call.request
            assert isinstance(request, PreparedRequest)
            found.append(request)
        return found

    return requests_sent


@pytest.fixture
def sent_urls(sent_requests: Callable[[], list[PreparedRequest]]) -> Callable[[], list[str]]:
    """Return a function listing the full URLs sent so far, in order."""

    def urls() -> list[str]:
        return [request.url or "" for request in sent_requests()]

    return urls
