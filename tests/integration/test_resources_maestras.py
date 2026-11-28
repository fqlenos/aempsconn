"""Exact requests of ``maestras`` (O17)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import responses
from responses import matchers

from aempsconn import AempsConn, QueryValidationError
from aempsconn.enums import Maestra
from aempsconn.models import ItemModel
from aempsconn.query import MaestrasFilter

Loader = Callable[[str], Any]
Urls = Callable[[], list[str]]

O17_PARAMETERS: list[tuple[dict[str, Any], Callable[[MaestrasFilter], MaestrasFilter], str]] = [
    ({"nombre": "metformina"}, lambda f: f.nombre.equals("metformina"), "nombre=metformina"),
    ({"id": 2338}, lambda f: f.id.equals(2338), "Id=2338"),
    ({"codigo": "A10BA02"}, lambda f: f.codigo.equals("A10BA02"), "codigo=A10BA02"),
    ({"estupefaciente": True}, lambda f: f.estupefaciente.equals(True), "estupefaciente=1"),
    ({"psicotropo": True}, lambda f: f.psicotropo.equals(True), "psicotropo=1"),
    ({"estuopsico": True}, lambda f: f.estuopsico.equals(True), "estuopsico=1"),
    ({"enuso": False}, lambda f: f.en_uso.equals(False), "enuso=0"),
    ({"pagina": 2}, lambda f: f.pagina.equals(2), "pagina=2"),
]
O17_IDS = [next(iter(kwargs)) for kwargs, _, _ in O17_PARAMETERS]


def paged(query: str) -> str:
    """Every page request carries ``pagina``; page 1 is sent when none is given."""
    return query if "pagina=" in query else f"{query}&pagina=1"


@pytest.fixture
def body(cima_fixture: Loader) -> dict[str, Any]:
    return dict(cima_fixture("maestras_1_metformina.json"))


def page_for(body: dict[str, Any], kwargs: dict[str, Any]) -> dict[str, Any]:
    number = kwargs.get("pagina", 1)
    return {**body, "pagina": number, "totalFilas": (number - 1) * 200 + len(body["resultados"])}


@pytest.mark.parametrize(("kwargs", "dsl", "query"), O17_PARAMETERS, ids=O17_IDS)
def test_o17_each_parameter_exact_query(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    body: dict[str, Any],
    kwargs: dict[str, Any],
    dsl: Callable[[MaestrasFilter], MaestrasFilter],
    query: str,
) -> None:
    full_query = paged(f"maestra=1&{query}")
    mocked.get(f"{base_url}/maestras", match=[matchers.query_string_matcher(full_query)], json=page_for(body, kwargs))
    found = list(client.maestras.get(maestra=Maestra.PRINCIPIOS_ACTIVOS, **kwargs))
    assert all(isinstance(item, ItemModel) for item in found)
    assert [item.item_id for item in found] == [item["id"] for item in body["resultados"]]
    assert sent_urls() == [f"{base_url}/maestras?{full_query}"]


@pytest.mark.parametrize(("kwargs", "dsl", "query"), O17_PARAMETERS, ids=O17_IDS)
def test_o17_dsl_and_keywords_send_identical_requests(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    body: dict[str, Any],
    kwargs: dict[str, Any],
    dsl: Callable[[MaestrasFilter], MaestrasFilter],
    query: str,
) -> None:
    full_query = paged(f"maestra=1&{query}")
    mocked.get(f"{base_url}/maestras", match=[matchers.query_string_matcher(full_query)], json=page_for(body, kwargs))
    list(client.maestras.get(maestra=1, **kwargs))
    list(client.maestras.get(dsl(MaestrasFilter().maestra.equals(1))))
    keyword_url, dsl_url = sent_urls()
    assert keyword_url == dsl_url == f"{base_url}/maestras?{full_query}"


@pytest.mark.parametrize("maestra", list(Maestra), ids=[member.name for member in Maestra])
def test_o17_every_catalogue(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, maestra: Maestra
) -> None:
    mocked.get(
        f"{base_url}/maestras",
        match=[matchers.query_string_matcher(f"maestra={maestra.value}&pagina=1")],
        json={"totalFilas": 0, "pagina": 1, "tamanioPagina": 200, "resultados": []},
    )
    assert list(client.maestras.get(maestra=maestra)) == []
    assert sent_urls() == [f"{base_url}/maestras?maestra={maestra.value}&pagina=1"]


def test_o17_laboratories_carry_only_a_name(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    # User Story 1, scenario 4, and D22.
    body = cima_fixture("maestras_6_cinfa.json")
    mocked.get(
        f"{base_url}/maestras",
        match=[matchers.query_string_matcher("maestra=6&nombre=cinfa&pagina=1")],
        json=body,
    )
    (item,) = client.maestras.get(maestra=Maestra.LABORATORIOS, nombre="cinfa")
    assert item.nombre == body["resultados"][0]["nombre"]
    assert (item.item_id, item.codigo) == (None, None)


def test_o17_id_is_sent_with_the_documented_spelling(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, body: dict[str, Any]
) -> None:
    # D21 regression: the DSL used to send "id".
    mocked.get(f"{base_url}/maestras", json=body)
    list(client.maestras.get(MaestrasFilter().maestra.equals(1).id.equals(5)))
    assert sent_urls() == [f"{base_url}/maestras?maestra=1&Id=5&pagina=1"]


def test_o17_enuso_true_sends_nothing(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, body: dict[str, Any]
) -> None:
    mocked.get(f"{base_url}/maestras", match=[matchers.query_string_matcher("maestra=1&pagina=1")], json=body)
    list(client.maestras.get(maestra=1, enuso=True))
    assert sent_urls() == [f"{base_url}/maestras?maestra=1&pagina=1"]


def test_o17_missing_maestra_is_rejected(client: AempsConn, mocked: responses.RequestsMock) -> None:
    # D20: without maestra CIMA answers 204, so the call is rejected first.
    with pytest.raises(QueryValidationError) as keyword:
        client.maestras.get()  # type: ignore[call-overload]  # the missing argument is under test
    with pytest.raises(QueryValidationError) as legacy:
        client.maestras.get(MaestrasFilter().nombre.equals("x"))
    assert keyword.value.parameter == legacy.value.parameter == "maestra"
    assert len(mocked.calls) == 0


@pytest.mark.parametrize("maestra", [2, 5, 17, 0, "6", True])
def test_o17_unknown_catalogue_is_rejected(client: AempsConn, mocked: responses.RequestsMock, maestra: Any) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.maestras.get(maestra=maestra)
    assert info.value.parameter == "maestra"
    assert info.value.accepted is not None
    assert "6 (LABORATORIOS)" in info.value.accepted
    assert len(mocked.calls) == 0


def test_o17_filter_and_keywords_cannot_be_mixed(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.maestras.get(  # type: ignore[call-overload]  # the mixed call is under test
            MaestrasFilter().maestra.equals(1), id=3
        )
    assert info.value.parameter == "filter"
    assert "(id)" in str(info.value)
    assert len(mocked.calls) == 0
