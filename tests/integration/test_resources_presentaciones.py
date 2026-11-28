"""Exact requests of ``presentaciones`` (O4) and ``presentacion/{cn}`` (O5)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import responses
from responses import matchers

from aempsconn import AempsConn, QueryValidationError
from aempsconn.models import PresentacionDetalleModel, PresentacionesModel
from aempsconn.query import PresentacionesFilter

Loader = Callable[[str], Any]
PageMaker = Callable[..., dict[str, Any]]
Urls = Callable[[], list[str]]

O4_PARAMETERS: list[tuple[dict[str, Any], Callable[[], PresentacionesFilter], str]] = [
    ({"cn": "712729"}, lambda: PresentacionesFilter().cn.equals("712729"), "cn=712729"),
    ({"nregistro": "51347"}, lambda: PresentacionesFilter().nregistro.equals("51347"), "nregistro=51347"),
    ({"vmp": "270671000140106"}, lambda: PresentacionesFilter().vmp.equals("270671000140106"), "vmp=270671000140106"),
    ({"vmpp": 1234}, lambda: PresentacionesFilter().vmpp.equals("1234"), "vmpp=1234"),
    ({"idpractiv1": 2338}, lambda: PresentacionesFilter().id_pactivo1.equals("2338"), "idpractiv1=2338"),
    ({"comerc": False}, lambda: PresentacionesFilter().comercializado.equals(False), "comerc=0"),
    ({"estupefaciente": True}, lambda: PresentacionesFilter().estupefaciente.equals(True), "estupefaciente=1"),
    ({"psicotropo": True}, lambda: PresentacionesFilter().psicotropo.equals(True), "psicotropo=1"),
    ({"estuopsico": True}, lambda: PresentacionesFilter().estuopsico.equals(True), "estuopsico=1"),
    ({"pagina": 3}, lambda: PresentacionesFilter().pagina.equals(3), "pagina=3"),
]
O4_IDS = [next(iter(kwargs)) for kwargs, _, _ in O4_PARAMETERS]


def paged(query: str) -> str:
    """Every page request carries ``pagina``; page 1 is sent when none is given."""
    return query if "pagina=" in query else f"{query}&pagina=1"


def o4_body(cima_fixture: Loader, make_page: PageMaker, kwargs: dict[str, Any]) -> tuple[list[Any], dict[str, Any]]:
    items = cima_fixture("presentaciones.json")["resultados"]
    number = kwargs.get("pagina", 1)
    return items, make_page(items, total=(number - 1) * 200 + len(items), page=number)


@pytest.mark.parametrize(("kwargs", "dsl", "query"), O4_PARAMETERS, ids=O4_IDS)
def test_o4_each_parameter_exact_query(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
    kwargs: dict[str, Any],
    dsl: Callable[[], PresentacionesFilter],
    query: str,
) -> None:
    items, body = o4_body(cima_fixture, make_page, kwargs)
    mocked.get(f"{base_url}/presentaciones", match=[matchers.query_string_matcher(paged(query))], json=body)
    found = list(client.presentaciones.get(**kwargs))
    assert all(isinstance(item, PresentacionesModel) for item in found)
    assert [item.cn for item in found] == [item["cn"] for item in items]
    assert sent_urls() == [f"{base_url}/presentaciones?{paged(query)}"]


def test_o4_no_arguments_send_only_the_page(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    # Every page, page 1 included, carries pagina and nothing else.
    item = cima_fixture("presentaciones.json")["resultados"][0]
    total = 401
    for number in (1, 2, 3):
        start = (number - 1) * 200
        mocked.get(
            f"{base_url}/presentaciones",
            match=[matchers.query_string_matcher(f"pagina={number}")],
            json=make_page(
                [{**item, "cn": str(n)} for n in range(start, min(start + 200, total))], total=total, page=number
            ),
        )
    assert [found.cn for found in client.presentaciones.get()] == [str(n) for n in range(total)]
    assert sent_urls() == [f"{base_url}/presentaciones?pagina={number}" for number in (1, 2, 3)]


@pytest.mark.parametrize(("kwargs", "dsl", "query"), O4_PARAMETERS, ids=O4_IDS)
def test_o4_dsl_and_keywords_send_identical_requests(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
    kwargs: dict[str, Any],
    dsl: Callable[[], PresentacionesFilter],
    query: str,
) -> None:
    _, body = o4_body(cima_fixture, make_page, kwargs)
    mocked.get(f"{base_url}/presentaciones", match=[matchers.query_string_matcher(paged(query))], json=body)
    list(client.presentaciones.get(**kwargs))
    list(client.presentaciones.get(dsl()))
    keyword_url, dsl_url = sent_urls()
    assert keyword_url == dsl_url == f"{base_url}/presentaciones?{paged(query)}"


def test_o4_combined_parameters(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    _, body = o4_body(cima_fixture, make_page, {})
    query = "nregistro=51347&comerc=1"
    mocked.get(f"{base_url}/presentaciones", match=[matchers.query_string_matcher(paged(query))], json=body)
    list(client.presentaciones.get(comerc=True, nregistro="51347", estupefaciente=False))
    assert sent_urls() == [f"{base_url}/presentaciones?{paged(query)}"]


@pytest.mark.parametrize(
    ("kwargs", "parameter"),
    [({"vmp": "x"}, "vmp"), ({"cn": ""}, "cn"), ({"idpractiv1": True}, "idpractiv1"), ({"pagina": -1}, "pagina")],
)
def test_o4_invalid_values_are_rejected(
    client: AempsConn, mocked: responses.RequestsMock, kwargs: dict[str, Any], parameter: str
) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.presentaciones.get(**kwargs)
    assert info.value.parameter == parameter
    assert len(mocked.calls) == 0


# --- O5 presentacion/{cn} -----------------------------------------------------------


def test_o5_lookup_uses_the_path(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, cima_fixture: Loader
) -> None:
    body = cima_fixture("presentacion_712729.json")
    mocked.get(
        f"{base_url}/presentacion/712729",
        match=[matchers.query_string_matcher(""), matchers.header_matcher({"Accept": "application/json"})],
        json=body,
    )
    found = client.presentacion.get(cn="712729")
    assert isinstance(found, PresentacionDetalleModel)
    assert (found.cn, found.nregistro) == ("712729", "51347")
    assert found.atcs is not None
    assert sent_urls() == [f"{base_url}/presentacion/712729"]


def test_o5_no_content_returns_none(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(f"{base_url}/presentacion/000000", status=204)
    assert client.presentacion.get(cn="000000") is None


@pytest.mark.parametrize("cn", ["../medicamentos", "71/27", "712729?x=1", "7127#29", "71 27", ""])
def test_o5_path_injection_is_rejected(client: AempsConn, mocked: responses.RequestsMock, cn: str) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.presentacion.get(cn=cn)
    assert info.value.parameter == "cn"
    assert len(mocked.calls) == 0


def test_o5_special_characters_are_percent_encoded(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls
) -> None:
    mocked.get(f"{base_url}/presentacion/71%2527", status=204)
    assert client.presentacion.get(cn="71%27") is None
    assert sent_urls() == [f"{base_url}/presentacion/71%2527"]
