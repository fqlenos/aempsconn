"""Exact requests of ``vmpp`` (O8), including the tree view."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import responses
from responses import matchers

from aempsconn import AempsConn, QueryValidationError
from aempsconn.models import DescripcionClinicaModel, VmpArbolModel
from aempsconn.query import VmppArbolFilter, VmppFilter

Loader = Callable[[str], Any]
PageMaker = Callable[..., dict[str, Any]]
Urls = Callable[[], list[str]]

O8_PARAMETERS: list[tuple[dict[str, Any], Callable[[], VmppFilter], str]] = [
    ({"practiv1": "metotrexato"}, lambda: VmppFilter().pactivo1.equals("metotrexato"), "practiv1=metotrexato"),
    ({"idpractiv1": 2338}, lambda: VmppFilter().id_pactivo1.equals("2338"), "idpractiv1=2338"),
    ({"dosis": "25 mg"}, lambda: VmppFilter().dosis.equals("25 mg"), "dosis=25+mg"),
    ({"forma": "comprimido"}, lambda: VmppFilter().forma.equals("comprimido"), "forma=comprimido"),
    ({"atc": "L01BA01"}, lambda: VmppFilter().atc.equals("L01BA01"), "atc=L01BA01"),
    ({"nombre": "metotrexato"}, lambda: VmppFilter().nombre.equals("metotrexato"), "nombre=metotrexato"),
    ({"pagina": 2}, lambda: VmppFilter().pagina.equals(2), "pagina=2"),
]
O8_IDS = [next(iter(kwargs)) for kwargs, _, _ in O8_PARAMETERS]


def paged(query: str) -> str:
    """Every page request carries ``pagina``; page 1 is sent when none is given."""
    return query if "pagina=" in query else f"{query}&pagina=1"


def body_for(cima_fixture: Loader, make_page: PageMaker, name: str, number: int = 1) -> tuple[list[Any], Any]:
    items = cima_fixture(name)["resultados"]
    return items, make_page(items, total=(number - 1) * 200 + len(items), page=number)


@pytest.mark.parametrize(("kwargs", "dsl", "query"), O8_PARAMETERS, ids=O8_IDS)
def test_o8_each_parameter_exact_query(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
    kwargs: dict[str, Any],
    dsl: Callable[[], VmppFilter],
    query: str,
) -> None:
    items, body = body_for(cima_fixture, make_page, "vmpp.json", kwargs.get("pagina", 1))
    mocked.get(f"{base_url}/vmpp", match=[matchers.query_string_matcher(paged(query))], json=body)
    found = list(client.vmpp.get(**kwargs))
    assert all(isinstance(item, DescripcionClinicaModel) for item in found)
    assert [item.vmpp for item in found] == [item["vmpp"] for item in items]
    assert sent_urls() == [f"{base_url}/vmpp?{paged(query)}"]


@pytest.mark.parametrize(("kwargs", "dsl", "query"), O8_PARAMETERS, ids=O8_IDS)
def test_o8_dsl_and_keywords_send_identical_requests(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
    kwargs: dict[str, Any],
    dsl: Callable[[], VmppFilter],
    query: str,
) -> None:
    _, body = body_for(cima_fixture, make_page, "vmpp.json", kwargs.get("pagina", 1))
    mocked.get(f"{base_url}/vmpp", match=[matchers.query_string_matcher(paged(query))], json=body)
    list(client.vmpp.get(**kwargs))
    list(client.vmpp.get(dsl()))
    keyword_url, dsl_url = sent_urls()
    assert keyword_url == dsl_url == f"{base_url}/vmpp?{paged(query)}"


def test_o8_tree_mode_returns_the_vmp_tree(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    # D23: modoArbol=1 returns an observed, undocumented shape.
    items, body = body_for(cima_fixture, make_page, "vmpp_modo_arbol.json")
    query = "practiv1=metformina&modoArbol=1&pagina=1"
    mocked.get(f"{base_url}/vmpp", match=[matchers.query_string_matcher(query)], json=body)
    found = list(client.vmpp.get(practiv1="metformina", modoArbol=True))
    assert all(isinstance(item, VmpArbolModel) for item in found)
    assert [item.idVmp for item in found] == [item["idVmp"] for item in items]
    assert found[0].vmpps is not None
    assert [pack.idVmpp for pack in found[0].vmpps] == [pack["idVmpp"] for pack in items[0]["vmpps"]]
    # The legacy filter sends the same request and parses the same tree.
    legacy = list(client.vmpp.get(VmppFilter().pactivo1.equals("metformina").modo_arbol.equals(True)))
    assert legacy == found
    assert sent_urls() == [f"{base_url}/vmpp?{query}"] * 2


def test_o8_tree_mode_false_sends_nothing(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    _, body = body_for(cima_fixture, make_page, "vmpp.json")
    mocked.get(f"{base_url}/vmpp", match=[matchers.query_string_matcher("nombre=x&pagina=1")], json=body)
    found = list(client.vmpp.get(nombre="x", modoArbol=False))
    assert all(isinstance(item, DescripcionClinicaModel) for item in found)
    assert sent_urls() == [f"{base_url}/vmpp?nombre=x&pagina=1"]


@pytest.mark.parametrize(
    ("kwargs", "parameter"),
    [({"idpractiv1": "x"}, "idpractiv1"), ({"modoArbol": 1.0}, "modoArbol"), ({"nombre": " "}, "nombre")],
)
def test_o8_invalid_values_are_rejected(
    client: AempsConn, mocked: responses.RequestsMock, kwargs: dict[str, Any], parameter: str
) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.vmpp.get(**kwargs)
    assert info.value.parameter == parameter
    assert len(mocked.calls) == 0


def test_o8_legacy_tree_filter_is_typed_and_parsed_as_the_tree(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    # The 1.1.1 chained call: modo_arbol.equals(True) returns a VmppArbolFilter,
    # so the result is typed PagedResult[VmpArbolModel] and yields the tree.
    items, body = body_for(cima_fixture, make_page, "vmpp_modo_arbol.json")
    query = "nombre=*metformina*&modoArbol=1&pagina=1"
    mocked.get(f"{base_url}/vmpp", match=[matchers.query_string_matcher(query)], json=body)
    tree_query = VmppFilter().nombre.contains("metformina").modo_arbol.equals(True).pagina.equals(1)
    assert isinstance(tree_query, VmppArbolFilter)
    found: list[VmpArbolModel] = list(client.vmpp.get(filter=tree_query))
    assert [item.idVmp for item in found] == [item["idVmp"] for item in items]
    assert sent_urls() == [f"{base_url}/vmpp?nombre=%2Ametformina%2A&modoArbol=1&pagina=1"]


def test_o8_in_place_tree_flag_is_rejected_before_sending(client: AempsConn, mocked: responses.RequestsMock) -> None:
    # Decision 2026-11-28: a VmppFilter kept in a variable cannot change its
    # static type, so the tree view must go through the returned VmppArbolFilter.
    query = VmppFilter().nombre.equals("x")
    tree_query = query.modo_arbol.equals(True)
    assert tree_query.query is query.query
    with pytest.raises(QueryValidationError, match=r"modo_arbol\.equals\(True\)") as info:
        client.vmpp.get(query)
    assert info.value.parameter == "modoArbol"
    assert info.value.accepted == "the VmppArbolFilter returned by modo_arbol.equals(True)"
    assert len(mocked.calls) == 0


def test_o8_tree_filter_built_directly_requests_the_tree(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    _, body = body_for(cima_fixture, make_page, "vmpp_modo_arbol.json")
    mocked.get(f"{base_url}/vmpp", json=body)
    found = list(client.vmpp.get(VmppArbolFilter().atc.equals("A10BA02")))
    assert all(isinstance(item, VmpArbolModel) for item in found)
    assert sent_urls() == [f"{base_url}/vmpp?modoArbol=1&atc=A10BA02&pagina=1"]


def test_o8_tree_filter_without_the_flag_is_rejected(client: AempsConn, mocked: responses.RequestsMock) -> None:
    tree_query = VmppArbolFilter().nombre.equals("x")
    tree_query.query.pop(0)
    with pytest.raises(QueryValidationError) as info:
        client.vmpp.get(tree_query)
    assert info.value.parameter == "modoArbol"
    assert len(mocked.calls) == 0
