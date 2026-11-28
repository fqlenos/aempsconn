"""Exact requests of ``buscarEnFichaTecnica`` (O3)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest
import responses
from requests import PreparedRequest
from responses import matchers

from aempsconn import AempsConn, CriterioFichaTecnica, HTTPStatusError, PagedResult, QueryValidationError
from aempsconn.enums import Contiene
from aempsconn.models import MedicamentosModel

Loader = Callable[[str], Any]
PageMaker = Callable[..., dict[str, Any]]
Requests = Callable[[], list[PreparedRequest]]

ACIDEZ = CriterioFichaTecnica(seccion="4.1", texto="acidez", contiene=Contiene.SI)
ESTOMAGO = CriterioFichaTecnica(seccion="4.1", texto="estómago", contiene=Contiene.NO)
BODY = [
    {"seccion": "4.1", "texto": "acidez", "contiene": 1},
    {"seccion": "4.1", "texto": "estómago", "contiene": 2},
]


@pytest.fixture
def page(cima_fixture: Loader, make_page: PageMaker) -> dict[str, Any]:
    items = cima_fixture("buscar_en_ficha_tecnica.json")["resultados"]
    return make_page(items, total=len(items), page=1)


def register(
    mocked: responses.RequestsMock, base_url: str, body: list[dict[str, Any]], response: Any, query: str = "pagina=1"
) -> None:
    mocked.post(
        f"{base_url}/buscarEnFichaTecnica",
        match=[
            matchers.json_params_matcher(body),
            matchers.query_string_matcher(query),
            matchers.header_matcher({"Accept": "application/json", "Content-Type": "application/json"}),
        ],
        json=response,
    )


def test_o3_sends_the_criteria_as_a_json_body(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_requests: Requests,
    page: dict[str, Any],
) -> None:
    # User Story 1, scenario 3: contains = 1, does not contain = 2 (D6).
    register(mocked, base_url, BODY, page)
    results = client.buscar_en_ficha_tecnica.get([ACIDEZ, ESTOMAGO])
    assert isinstance(results, PagedResult)
    found = list(results)
    assert all(isinstance(item, MedicamentosModel) for item in found)
    assert [item.nregistro for item in found] == [item["nregistro"] for item in page["resultados"]]
    (request,) = sent_requests()
    assert request.method == "POST"
    assert request.url == f"{base_url}/buscarEnFichaTecnica?pagina=1"
    assert request.body is not None
    assert json.loads(request.body) == BODY


def test_o3_contiene_from_booleans(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, page: dict[str, Any]
) -> None:
    register(mocked, base_url, BODY, page)
    criterios = [CriterioFichaTecnica("4.1", "acidez", True), CriterioFichaTecnica("4.1", "estómago", False)]
    assert len(list(client.buscar_en_ficha_tecnica.get(criterios))) == len(page["resultados"])


def test_o3_pagina_is_a_query_parameter(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_requests: Requests,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    # D7: the page goes in the query string, the criteria in the body.
    items = cima_fixture("buscar_en_ficha_tecnica.json")["resultados"]
    register(mocked, base_url, BODY[:1], make_page(items, total=200 + len(items), page=2), query="pagina=2")
    assert len(list(client.buscar_en_ficha_tecnica.get([ACIDEZ], pagina=2))) == len(items)
    assert [request.url for request in sent_requests()] == [f"{base_url}/buscarEnFichaTecnica?pagina=2"]


def test_o3_later_pages_repeat_the_body(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_requests: Requests,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    item = cima_fixture("buscar_en_ficha_tecnica.json")["resultados"][0]
    first = [{**item, "nregistro": str(n)} for n in range(200)]
    register(mocked, base_url, BODY[:1], make_page(first, total=201, page=1))
    register(mocked, base_url, BODY[:1], make_page([item], total=201, page=2), query="pagina=2")
    assert len(list(client.buscar_en_ficha_tecnica.get([ACIDEZ]))) == 201
    sent = sent_requests()
    assert [request.url for request in sent] == [
        f"{base_url}/buscarEnFichaTecnica?pagina=1",
        f"{base_url}/buscarEnFichaTecnica?pagina=2",
    ]
    assert sent[0].body == sent[1].body


def test_o3_is_retried_like_a_read(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    no_sleep: list[float],
    page: dict[str, Any],
) -> None:
    # The search only reads data, so a 503 is retried although it is a POST.
    mocked.post(
        f"{base_url}/buscarEnFichaTecnica",
        status=503,
        json={"error": "busy"},
        headers={"Retry-After": "1"},
    )
    register(mocked, base_url, BODY, page)
    assert len(list(client.buscar_en_ficha_tecnica.get([ACIDEZ, ESTOMAGO]))) == len(page["resultados"])
    assert no_sleep == [1.0]
    assert len(mocked.calls) == 2


def test_o3_server_error_after_retries(
    mocked: responses.RequestsMock, base_url: str, no_sleep: list[float], cima_fixture: Loader
) -> None:
    mocked.post(f"{base_url}/buscarEnFichaTecnica", status=500, json=cima_fixture("error_500_consulta.json"))
    with AempsConn(retries=1) as client, pytest.raises(HTTPStatusError) as info:
        list(client.buscar_en_ficha_tecnica.get([ACIDEZ]))
    assert info.value.status_code == 500
    assert info.value.method == "POST"
    assert "Error al realizar la consulta" in info.value.body_excerpt
    assert len(mocked.calls) == 2


@pytest.mark.parametrize("criterios", [[], (), "4.1", None, [{"seccion": "4.1", "texto": "x", "contiene": 1}]])
def test_o3_invalid_criteria_are_rejected(client: AempsConn, mocked: responses.RequestsMock, criterios: Any) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.buscar_en_ficha_tecnica.get(criterios)
    assert info.value.parameter == "criterios"
    assert len(mocked.calls) == 0


@pytest.mark.parametrize("seccion", ["11", "0", "4.1.1.1", "cuatro"])
def test_o3_bad_section_is_rejected(seccion: str) -> None:
    with pytest.raises(QueryValidationError) as info:
        CriterioFichaTecnica(seccion, "acidez", Contiene.SI)
    assert info.value.parameter == "seccion"


def test_o3_bad_page_is_rejected(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.buscar_en_ficha_tecnica.get([ACIDEZ], pagina=0)
    assert info.value.parameter == "pagina"
    assert len(mocked.calls) == 0
