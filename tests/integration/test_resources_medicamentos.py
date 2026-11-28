"""Exact requests of ``medicamentos`` (O1) and ``medicamento`` (O2)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import responses
from responses import matchers

from aempsconn import AempsConn, PagedResult, QueryValidationError
from aempsconn.enums import Sust
from aempsconn.models import MedicamentoModel, MedicamentosModel
from aempsconn.query import MedicamentoFilter, MedicamentosFilter

Loader = Callable[[str], Any]
PageMaker = Callable[..., dict[str, Any]]
Urls = Callable[[], list[str]]


@pytest.fixture
def page(cima_fixture: Loader, make_page: PageMaker) -> dict[str, Any]:
    """A consistent one-page envelope of real ``medicamentos`` items."""
    items = cima_fixture("medicamentos.json")["resultados"]
    return make_page(items, total=len(items), page=1)


def paged(query: str) -> str:
    """Every page request carries ``pagina``; page 1 is sent when none is given."""
    return query if "pagina=" in query else f"{query}&pagina=1"


def register(mocked: responses.RequestsMock, base_url: str, query: str, body: Any) -> None:
    mocked.get(
        f"{base_url}/medicamentos",
        match=[matchers.query_string_matcher(paged(query)), matchers.header_matcher({"Accept": "application/json"})],
        json=body,
    )


# (keyword arguments, DSL chain, exact query string)
O1_PARAMETERS: list[tuple[dict[str, Any], Callable[[], MedicamentosFilter], str]] = [
    ({"nombre": "metformina"}, lambda: MedicamentosFilter().nombre.equals("metformina"), "nombre=metformina"),
    ({"laboratorio": "cinfa"}, lambda: MedicamentosFilter().laboratorio.equals("cinfa"), "laboratorio=cinfa"),
    ({"practiv1": "metformina"}, lambda: MedicamentosFilter().pactivo1.equals("metformina"), "practiv1=metformina"),
    (
        {"practiv2": "sitagliptina"},
        lambda: MedicamentosFilter().pactivo2.equals("sitagliptina"),
        "practiv2=sitagliptina",
    ),
    ({"idpractiv1": 2338}, lambda: MedicamentosFilter().id_pactivo1.equals("2338"), "idpractiv1=2338"),
    ({"idpractiv2": "1234"}, lambda: MedicamentosFilter().id_pactivo2.equals("1234"), "idpractiv2=1234"),
    ({"cn": "712729"}, lambda: MedicamentosFilter().cod_nacional.equals("712729"), "cn=712729"),
    ({"atc": "A10BA02"}, lambda: MedicamentosFilter().atc.equals("A10BA02"), "atc=A10BA02"),
    ({"nregistro": "51347"}, lambda: MedicamentosFilter().num_registro.equals("51347"), "nregistro=51347"),
    ({"npactiv": 2}, lambda: MedicamentosFilter().num_pactivo.equals("2"), "npactiv=2"),
    ({"triangulo": True}, lambda: MedicamentosFilter().triangulo.equals(True), "triangulo=1"),
    ({"huerfano": False}, lambda: MedicamentosFilter().huerfano.equals(False), "huerfano=0"),
    ({"biosimilar": True}, lambda: MedicamentosFilter().biosimilar.equals(True), "biosimilar=1"),
    ({"sust": Sust.RESPIRATORIO_INHALATORIO}, lambda: MedicamentosFilter().sust.equals(4), "sust=4"),
    ({"vmp": "270671000140106"}, lambda: MedicamentosFilter().vmp.equals("270671000140106"), "vmp=270671000140106"),
    ({"comerc": True}, lambda: MedicamentosFilter().comercializado.equals(True), "comerc=1"),
    ({"autorizados": False}, lambda: MedicamentosFilter().autorizado.equals(False), "autorizados=0"),
    ({"receta": True}, lambda: MedicamentosFilter().receta.equals(True), "receta=1"),
    ({"estupefaciente": True}, lambda: MedicamentosFilter().estupefaciente.equals(True), "estupefaciente=1"),
    ({"psicotropo": True}, lambda: MedicamentosFilter().psicotropo.equals(True), "psicotropo=1"),
    ({"estuopsico": True}, lambda: MedicamentosFilter().estuopsico.equals(True), "estuopsico=1"),
    ({"pagina": 2}, lambda: MedicamentosFilter().pagina.equals(2), "pagina=2"),
]
O1_IDS = [next(iter(kwargs)) for kwargs, _, _ in O1_PARAMETERS]


@pytest.mark.parametrize(("kwargs", "dsl", "query"), O1_PARAMETERS, ids=O1_IDS)
def test_o1_each_parameter_exact_query(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    make_page: PageMaker,
    cima_fixture: Loader,
    kwargs: dict[str, Any],
    dsl: Callable[[], MedicamentosFilter],
    query: str,
) -> None:
    items = cima_fixture("medicamentos.json")["resultados"]
    number = 2 if "pagina" in kwargs else 1
    body = make_page(items, total=200 + len(items) if number == 2 else len(items), page=number)
    register(mocked, base_url, query, body)
    results = client.medicamentos.get(**kwargs)
    assert isinstance(results, PagedResult)
    found = list(results)
    assert [item.nregistro for item in found] == [item["nregistro"] for item in items]
    assert all(isinstance(item, MedicamentosModel) for item in found)
    assert sent_urls() == [f"{base_url}/medicamentos?{paged(query)}"]


@pytest.mark.parametrize(("kwargs", "dsl", "query"), O1_PARAMETERS, ids=O1_IDS)
def test_o1_dsl_and_keywords_send_identical_requests(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    make_page: PageMaker,
    cima_fixture: Loader,
    kwargs: dict[str, Any],
    dsl: Callable[[], MedicamentosFilter],
    query: str,
) -> None:
    # FR-012: both query styles produce the same request.
    items = cima_fixture("medicamentos.json")["resultados"]
    number = 2 if "pagina" in kwargs else 1
    body = make_page(items, total=200 + len(items) if number == 2 else len(items), page=number)
    register(mocked, base_url, query, body)
    list(client.medicamentos.get(**kwargs))
    list(client.medicamentos.get(dsl()))
    keyword_url, dsl_url = sent_urls()
    assert keyword_url == dsl_url == f"{base_url}/medicamentos?{paged(query)}"


def test_o1_combined_parameters(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, page: dict[str, Any]
) -> None:
    # User Story 1, scenario 1.
    query = "nombre=metformina&laboratorio=cinfa&sust=1&comerc=1&estupefaciente=1"
    register(mocked, base_url, query, page)
    results = client.medicamentos.get(
        nombre="metformina", comerc=True, laboratorio="cinfa", sust=1, estupefaciente=True, psicotropo=False
    )
    assert len(list(results)) == len(page["resultados"])
    assert sent_urls() == [f"{base_url}/medicamentos?{paged(query)}"]
    dsl = (
        MedicamentosFilter()
        .nombre.equals("metformina")
        .laboratorio.equals("cinfa")
        .sust.equals(1)
        .comercializado.equals(True)
        .estupefaciente.equals(True)
    )
    list(client.medicamentos.get(dsl))
    assert sent_urls()[1] == sent_urls()[0]


def test_o1_wildcards_are_sent_verbatim(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, page: dict[str, Any]
) -> None:
    # D25: the wildcard is an observed, undocumented feature passed through.
    register(mocked, base_url, "nombre=*formina*", page)
    list(client.medicamentos.get(nombre="*formina*"))
    assert sent_urls() == [f"{base_url}/medicamentos?nombre=%2Aformina%2A&pagina=1"]
    list(client.medicamentos.get(MedicamentosFilter().nombre.contains("formina")))
    assert sent_urls()[1] == sent_urls()[0]


@pytest.mark.parametrize(
    ("kwargs", "parameter"),
    [
        ({"sust": 6}, "sust"),
        ({"sust": 0}, "sust"),
        ({"sust": True}, "sust"),
        ({"npactiv": 0}, "npactiv"),
        ({"idpractiv1": "abc"}, "idpractiv1"),
        ({"vmp": -1}, "vmp"),
        ({"cn": "71 27"}, "cn"),
        ({"nombre": ""}, "nombre"),
        ({"comerc": "1"}, "comerc"),
        ({"pagina": 0}, "pagina"),
    ],
)
def test_o1_invalid_values_are_rejected_before_sending(
    client: AempsConn, mocked: responses.RequestsMock, kwargs: dict[str, Any], parameter: str
) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.medicamentos.get(**kwargs)
    assert info.value.parameter == parameter
    assert info.value.accepted
    assert len(mocked.calls) == 0


def test_o1_filter_and_keywords_cannot_be_mixed(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.medicamentos.get(MedicamentosFilter().nombre.equals("x"), comerc=True)
    assert info.value.parameter == "filter"
    assert len(mocked.calls) == 0


# --- O2 medicamento --------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "query", "fixture"),
    [
        ({"nregistro": "51347"}, "nregistro=51347", "medicamento_nregistro_51347.json"),
        ({"cn": "712729"}, "cn=712729", "medicamento_cn_712729.json"),
    ],
)
def test_o2_lookup(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    kwargs: dict[str, Any],
    query: str,
    fixture: str,
) -> None:
    body = cima_fixture(fixture)
    mocked.get(f"{base_url}/medicamento", match=[matchers.query_string_matcher(query)], json=body)
    found = client.medicamento.get(**kwargs)
    assert isinstance(found, MedicamentoModel)
    assert found.nregistro == "51347"
    assert found.nombre == body["nombre"]
    assert sent_urls() == [f"{base_url}/medicamento?{query}"]


@pytest.mark.parametrize("body", ["", "[]"])
def test_o2_no_content_returns_none(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, body: str
) -> None:
    # D2: an unknown registration number is answered with HTTP 204.
    mocked.get(
        f"{base_url}/medicamento",
        status=204 if not body else 200,
        body=body,
        content_type="application/json",
        match=[matchers.query_string_matcher("nregistro=0")],
    )
    assert client.medicamento.get(nregistro="0") is None


@pytest.mark.parametrize("kwargs", [{}, {"nregistro": "51347", "cn": "712729"}])
def test_o2_needs_exactly_one_identifier(
    client: AempsConn, mocked: responses.RequestsMock, kwargs: dict[str, Any]
) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.medicamento.get(**kwargs)
    assert info.value.parameter == "nregistro"
    assert len(mocked.calls) == 0


def test_o2_invalid_identifier_is_rejected(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.medicamento.get(cn="71 2729")
    assert info.value.parameter == "cn"
    assert len(mocked.calls) == 0


def test_o2_legacy_filter_yields_the_medicine(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
) -> None:
    mocked.get(
        f"{base_url}/medicamento",
        match=[matchers.query_string_matcher("nregistro=51347")],
        json=cima_fixture("medicamento_nregistro_51347.json"),
    )
    keyword = client.medicamento.get(nregistro="51347")
    legacy = list(client.medicamento.get(filter=MedicamentoFilter().nregistro.equals("51347")))
    assert [item.nregistro for item in legacy] == ["51347"]
    assert keyword == legacy[0]
    assert sent_urls()[0] == sent_urls()[1]


def test_o2_legacy_filter_and_keywords_cannot_be_mixed(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError):
        client.medicamento.get(  # type: ignore[call-overload]  # the mixed call is under test
            MedicamentoFilter().cn.equals("1"), nregistro="2"
        )
    assert len(mocked.calls) == 0
