"""Exact requests of ``psuministro`` (O6) and ``psuministro/{cn}`` (O7)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import responses
from responses import matchers

from aempsconn import AempsConn, PagedResult, QueryValidationError
from aempsconn.models import ProblemaSuministroModel

Loader = Callable[[str], Any]
PageMaker = Callable[..., dict[str, Any]]
Urls = Callable[[], list[str]]


def test_o6_lists_every_current_problem(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    items = cima_fixture("psuministro.json")["resultados"]
    mocked.get(
        f"{base_url}/psuministro",
        match=[matchers.query_string_matcher("pagina=1"), matchers.header_matcher({"Accept": "application/json"})],
        json=make_page(items, total=len(items), page=1),
    )
    results = client.psuministro.get()
    assert isinstance(results, PagedResult)
    found = list(results)
    assert all(isinstance(item, ProblemaSuministroModel) for item in found)
    assert [item.cn for item in found] == [item["cn"] for item in items]
    assert sent_urls() == [f"{base_url}/psuministro?pagina=1"]


def test_o6_no_arguments_send_only_the_page(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    # D16: psuministro answers with the pagination envelope. Every page,
    # page 1 included, carries pagina and nothing else.
    item = cima_fixture("psuministro.json")["resultados"][0]
    total = 401
    for number in (1, 2, 3):
        start = (number - 1) * 200
        mocked.get(
            f"{base_url}/psuministro",
            match=[matchers.query_string_matcher(f"pagina={number}")],
            json=make_page(
                [{**item, "cn": str(n)} for n in range(start, min(start + 200, total))], total=total, page=number
            ),
        )
    assert [problem.cn for problem in client.psuministro.get()] == [str(n) for n in range(total)]
    assert sent_urls() == [f"{base_url}/psuministro?pagina={number}" for number in (1, 2, 3)]


def test_o6_explicit_page(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
) -> None:
    body = {**cima_fixture("psuministro.json"), "pagina": 4}
    body["totalFilas"] = 600 + len(body["resultados"])
    mocked.get(f"{base_url}/psuministro", match=[matchers.query_string_matcher("pagina=4")], json=body)
    assert len(list(client.psuministro.get(pagina=4))) == len(body["resultados"])
    assert sent_urls() == [f"{base_url}/psuministro?pagina=4"]


def test_o7_problems_of_one_presentation(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    cima_fixture: Loader,
    make_page: PageMaker,
) -> None:
    item = cima_fixture("psuministro.json")["resultados"][0]
    mocked.get(
        f"{base_url}/psuministro/{item['cn']}",
        match=[matchers.query_string_matcher("pagina=1")],
        json=make_page([item], total=1, page=1),
    )
    found = list(client.psuministro.get(cn=item["cn"]))
    assert [problem.cn for problem in found] == [item["cn"]]
    assert sent_urls() == [f"{base_url}/psuministro/{item['cn']}?pagina=1"]


def test_o7_empty_envelope_yields_nothing(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    mocked.get(f"{base_url}/psuministro/712729", json=cima_fixture("psuministro_cn_empty.json"))
    results = client.psuministro.get(cn="712729")
    assert list(results) == []
    assert results.total == 0


def test_o7_with_page(client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls) -> None:
    mocked.get(
        f"{base_url}/psuministro/712729",
        match=[matchers.query_string_matcher("pagina=2")],
        json={"totalFilas": 0, "pagina": 2, "tamanioPagina": 200, "resultados": []},
    )
    assert list(client.psuministro.get(cn="712729", pagina=2)) == []
    assert sent_urls() == [f"{base_url}/psuministro/712729?pagina=2"]


@pytest.mark.parametrize(
    ("kwargs", "parameter"), [({"cn": "a/b"}, "cn"), ({"cn": " "}, "cn"), ({"pagina": 0}, "pagina")]
)
def test_o6_o7_invalid_values_are_rejected(
    client: AempsConn, mocked: responses.RequestsMock, kwargs: dict[str, Any], parameter: str
) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.psuministro.get(**kwargs)
    assert info.value.parameter == parameter
    assert len(mocked.calls) == 0
