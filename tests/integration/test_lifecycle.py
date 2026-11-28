"""Client lifecycle: one shared session, closing and use after close (scenario 6)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import pytest
import requests
import responses

from aempsconn import AempsConn, ClientClosedError
from aempsconn.query import MedicamentoFilter, MedicamentosFilter
from aempsconn.resources.base import Resource

RESOURCES = (
    "medicamento",
    "medicamentos",
    "presentaciones",
    "vmpp",
    "registro_cambios",
    "notas",
    "materiales",
)


def test_context_manager_closes_the_client() -> None:
    with AempsConn() as client:
        assert client.closed is False
        session = client._transport._session
    assert client.closed is True
    assert session.adapters["https://"].poolmanager.pools.keys() == set()


def test_context_manager_closes_on_error() -> None:
    client = AempsConn()
    with pytest.raises(RuntimeError), client:
        raise RuntimeError("boom")
    assert client.closed is True


def test_close_is_idempotent() -> None:
    client = AempsConn()
    client.close()
    client.close()
    assert client.closed is True


def test_concurrent_close_is_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    client = AempsConn()
    calls: list[int] = []
    original = requests.Session.close

    def counting_close(session: requests.Session) -> None:
        calls.append(1)
        original(session)

    monkeypatch.setattr(requests.Session, "close", counting_close)
    threads = [threading.Thread(target=client.close) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert calls == [1]
    assert client.closed is True


def test_use_after_close_raises_without_sending(mocked: responses.RequestsMock) -> None:
    client = AempsConn()
    client.close()
    with pytest.raises(ClientClosedError, match="closed"):
        list(client.medicamentos.get(nombre="x"))
    with pytest.raises(ClientClosedError):
        client.medicamentos.get(MedicamentosFilter().nombre.equals("x")).first_page()
    with pytest.raises(ClientClosedError):
        list(client.medicamento.get(MedicamentoFilter().nregistro.equals("51347")))
    assert len(mocked.calls) == 0


def test_result_created_before_close_fails_after_close(mocked: responses.RequestsMock) -> None:
    client = AempsConn()
    results = client.medicamentos.get(nombre="x")
    client.close()
    with pytest.raises(ClientClosedError):
        next(results)
    assert len(mocked.calls) == 0


def test_resources_are_created_once_and_share_one_session() -> None:
    # Regression: 1.1.1 built a new session on every resource attribute access.
    with AempsConn() as client:
        for name in RESOURCES:
            resource = getattr(client, name)
            assert getattr(client, name) is resource
            assert isinstance(resource, Resource)
            assert resource._transport is client._transport
            assert resource._config is client._config
        sessions = {id(getattr(client, name)._transport._session) for name in RESOURCES}
        assert len(sessions) == 1


def test_one_session_serves_every_request(
    mocked: responses.RequestsMock,
    base_url: str,
    cima_fixture: Callable[[str], Any],
    make_page: Callable[..., dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[requests.Session] = []
    original = requests.Session.__init__

    def tracking_init(session: requests.Session) -> None:
        created.append(session)
        original(session)

    monkeypatch.setattr(requests.Session, "__init__", tracking_init)
    items = cima_fixture("medicamentos.json")["resultados"]
    mocked.get(f"{base_url}/medicamentos", json=make_page(items, total=len(items), page=1))
    mocked.get(f"{base_url}/medicamento", json=cima_fixture("medicamento_nregistro_51347.json"))
    with AempsConn() as client:
        for _ in range(3):
            assert len(list(client.medicamentos.get(nombre="x"))) == len(items)
            assert len(list(client.medicamento.get(MedicamentoFilter().nregistro.equals("1")))) == 1
    assert len(created) == 1
    assert len(mocked.calls) == 6
