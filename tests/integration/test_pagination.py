"""Pagination through the client against mocked CIMA pages (User Story 2)."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import responses
from requests import PreparedRequest
from responses import matchers

from aempsconn import (
    AempsConn,
    HTTPStatusError,
    PagedResult,
    PaginationError,
    QueryValidationError,
    ResponseValidationError,
)
from aempsconn.models.medicamento import MedicamentosModel
from aempsconn.query import MedicamentosFilter

SIZE = 200
PageMaker = Callable[..., dict[str, Any]]


@pytest.fixture
def medicine(cima_fixture: Callable[[str], Any]) -> dict[str, Any]:
    """A real medicine list item recorded from CIMA."""
    item = cima_fixture("medicamentos.json")["resultados"][0]
    assert isinstance(item, dict)
    return item


@pytest.fixture
def client() -> Iterator[AempsConn]:
    with AempsConn() as instance:
        yield instance


def items_for(medicine: dict[str, Any], start: int, count: int) -> list[dict[str, Any]]:
    """Real items renumbered so that their position is visible in ``nregistro``."""
    return [{**medicine, "nregistro": str(start + i)} for i in range(count)]


def register_pages(
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
    total: int,
    *,
    query: dict[str, str] | None = None,
    pages: range | None = None,
) -> None:
    """Register consistent pages of ``total`` results, each matched by its query."""
    query = query or {"nombre": "metformina"}
    count = -(-total // SIZE)
    for number in pages or range(1, max(count, 1) + 1):
        start = (number - 1) * SIZE
        size = max(0, min(SIZE, total - start))
        page_query = {**query, "pagina": str(number)}
        mocked.get(
            f"{base_url}/medicamentos",
            match=[matchers.query_param_matcher(page_query)],
            json=make_page(items_for(medicine, start, size), total=total, page=number),
        )


def numbers(results: Iterator[MedicamentosModel]) -> list[int]:
    return [int(item.nregistro) for item in results]


def requested_pages(mocked: responses.RequestsMock) -> list[str | None]:
    pages: list[str | None] = []
    for call in mocked.calls:
        request = call.request
        assert isinstance(request, PreparedRequest)
        query = request.url.split("?", 1)[1] if request.url and "?" in request.url else ""
        params = dict(pair.split("=", 1) for pair in query.split("&") if pair)
        pages.append(params.get("pagina"))
    return pages


# --- User Story 2 scenarios ---------------------------------------------------


def test_401_results_take_exactly_three_ordered_requests(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    register_pages(mocked, base_url, make_page, medicine, 401)
    results = client.medicamentos.get(nombre="metformina")
    assert isinstance(results, PagedResult)
    assert numbers(results) == list(range(401))
    assert requested_pages(mocked) == ["1", "2", "3"]


def test_failed_page_raises_instead_of_returning_partial_data(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
    no_sleep: list[float],
) -> None:
    register_pages(mocked, base_url, make_page, medicine, 401, pages=range(1, 2))
    mocked.get(
        f"{base_url}/medicamentos",
        match=[matchers.query_param_matcher({"nombre": "metformina", "pagina": "2"})],
        status=500,
        json={"error": "Error al realizar la consulta"},
    )
    with pytest.raises(PaginationError) as info:
        list(client.medicamentos.get(nombre="metformina"))
    error = info.value
    assert error.page == 2
    assert "page: 2" in str(error)
    assert isinstance(error.__cause__, HTTPStatusError)
    assert error.__cause__.status_code == 500
    # Page 2 was retried; page 3 was never requested.
    assert requested_pages(mocked) == ["1", "2", "2", "2", "2"]


def test_taking_the_first_item_sends_one_request(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    register_pages(mocked, base_url, make_page, medicine, 401, pages=range(1, 2))
    results = client.medicamentos.get(nombre="metformina")
    first = next(results)
    assert first.nregistro == "0"
    assert len(mocked.calls) == 1
    assert results.total == 401
    assert len(mocked.calls) == 1
    results.close()


def test_prefetch_keeps_the_sequential_order(
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    total = 1_001
    register_pages(mocked, base_url, make_page, medicine, total)
    with AempsConn() as sequential:
        expected = numbers(sequential.medicamentos.get(nombre="metformina"))
    mocked.calls.reset()
    with AempsConn(max_workers=4) as prefetching:
        assert numbers(prefetching.medicamentos.get(nombre="metformina")) == expected
    assert expected == list(range(total))
    assert sorted(requested_pages(mocked), key=lambda page: int(page or 0)) == [
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
    ]


def test_prefetch_yields_in_page_order_when_pages_finish_out_of_order(
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    # Regression: 1.1.1 used as_completed and yielded pages in completion order.
    total = 1_000
    page_five_requested = threading.Event()

    def callback(request: PreparedRequest) -> tuple[int, dict[str, str], str]:
        number = int((request.url or "").rsplit("pagina=", 1)[1])
        if number == 5:
            page_five_requested.set()
        if number == 2:
            # Page 2 completes only after the last page was requested.
            assert page_five_requested.wait(timeout=5)
        start = (number - 1) * SIZE
        body = make_page(items_for(medicine, start, SIZE), total=total, page=number)
        return 200, {"Content-Type": "application/json"}, json.dumps(body)

    register_pages(mocked, base_url, make_page, medicine, total, pages=range(1, 2))
    for number in range(2, 6):
        mocked.add_callback(
            "GET",
            f"{base_url}/medicamentos",
            callback=callback,
            match=[matchers.query_param_matcher({"nombre": "metformina", "pagina": str(number)})],
        )
    with AempsConn(max_workers=4) as client:
        assert numbers(client.medicamentos.get(nombre="metformina")) == list(range(total))


def test_explicit_page_sends_one_request(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    register_pages(mocked, base_url, make_page, medicine, 401, query={"nombre": "x"}, pages=range(2, 3))
    results = client.medicamentos.get(MedicamentosFilter().nombre.equals("x").pagina.equals(2))
    assert numbers(results) == list(range(200, 400))
    assert requested_pages(mocked) == ["2"]


def test_explicit_page_past_the_end(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    cima_fixture: Callable[[str], Any],
) -> None:
    mocked.get(
        f"{base_url}/medicamentos",
        match=[matchers.query_param_matcher({"nombre": "x", "pagina": "2"})],
        json=cima_fixture("medicamentos_page_past_end.json"),
    )
    results = client.medicamentos.get(MedicamentosFilter().nombre.equals("x").pagina.equals(2))
    assert list(results) == []
    assert results.total == 0


def test_invalid_explicit_page_is_rejected_before_sending(client: AempsConn) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.medicamentos.get(MedicamentosFilter().pagina.equals(0))
    assert info.value.parameter == "pagina"


def test_page_past_the_end_is_never_requested(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    # Regression: 1.1.1 requested total // size + 1 pages, one past the end
    # for exact multiples of the page size (CIMA answers it with totalFilas 0).
    register_pages(mocked, base_url, make_page, medicine, 400)
    assert len(list(client.medicamentos.get(nombre="metformina"))) == 400
    assert requested_pages(mocked) == ["1", "2"]


@pytest.mark.parametrize("total", [0, 1, 200])
def test_single_page_results_take_one_request(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
    total: int,
) -> None:
    register_pages(mocked, base_url, make_page, medicine, total)
    assert len(list(client.medicamentos.get(nombre="metformina"))) == total
    assert len(mocked.calls) == 1


def test_pages_and_first_page(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    register_pages(mocked, base_url, make_page, medicine, 401)
    results = client.medicamentos.get(nombre="metformina")
    first = results.first_page()
    assert (first.number, first.size, first.total, len(first.items)) == (1, 200, 401, 200)
    assert isinstance(first.items[0], MedicamentosModel)
    assert [len(page.items) for page in results.pages()] == [200, 200, 1]
    assert len(mocked.calls) == 3


# --- regressions: silent truncation -------------------------------------------


def test_short_page_is_an_error_not_a_truncation(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    register_pages(mocked, base_url, make_page, medicine, 401, pages=range(1, 2))
    mocked.get(
        f"{base_url}/medicamentos",
        match=[matchers.query_param_matcher({"nombre": "metformina", "pagina": "2"})],
        json=make_page(items_for(medicine, 200, 150), total=401, page=2),
    )
    with pytest.raises(PaginationError) as info:
        list(client.medicamentos.get(nombre="metformina"))
    assert (info.value.page, info.value.expected, info.value.received) == (2, 200, 150)


def test_empty_page_before_the_end_is_an_error(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
    cima_fixture: Callable[[str], Any],
) -> None:
    register_pages(mocked, base_url, make_page, medicine, 401, pages=range(1, 2))
    mocked.get(
        f"{base_url}/medicamentos",
        match=[matchers.query_param_matcher({"nombre": "metformina", "pagina": "2"})],
        json=cima_fixture("medicamentos_page_past_end.json"),
    )
    with pytest.raises(PaginationError) as info:
        list(client.medicamentos.get(nombre="metformina"))
    assert info.value.page == 2
    assert info.value.received == 0


def test_no_content_instead_of_an_envelope_is_an_error(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.get(f"{base_url}/medicamentos", status=204)
    with pytest.raises(PaginationError, match="no pagination envelope"):
        list(client.medicamentos.get(nombre="metformina"))


def test_invalid_item_on_page_one_raises_the_validation_error(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    # Decision 2026-11-28: like a fetch failure of page 1, it is not wrapped.
    broken = {key: value for key, value in medicine.items() if key != "nombre"}
    mocked.get(f"{base_url}/medicamentos", json=make_page([broken], total=1, page=1))
    with pytest.raises(ResponseValidationError) as info:
        list(client.medicamentos.get(nombre="metformina"))
    assert not isinstance(info.value, PaginationError)
    assert info.value.endpoint == "medicamentos"
    assert info.value.__cause__ is not None
    assert str(info.value) == "GET medicamentos: the response does not match the expected structure: nombre: missing"


def test_invalid_item_on_a_later_page_is_a_pagination_error(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    broken = {key: value for key, value in medicine.items() if key != "nombre"}
    mocked.get(
        f"{base_url}/medicamentos",
        json=make_page([medicine] * 200, total=201, page=1),
        match=[matchers.query_param_matcher({"nombre": "metformina", "pagina": "1"})],
    )
    mocked.get(
        f"{base_url}/medicamentos",
        json=make_page([broken], total=201, page=2),
        match=[matchers.query_param_matcher({"nombre": "metformina", "pagina": "2"})],
    )
    with pytest.raises(PaginationError) as info:
        list(client.medicamentos.get(nombre="metformina"))
    cause = info.value.__cause__
    assert isinstance(cause, ResponseValidationError)
    assert cause.endpoint == "medicamentos"
    assert cause.__cause__ is not None
    assert info.value.page == 2
    assert str(info.value) == (
        "GET medicamentos: page 2 holds invalid results: "
        "the response does not match the expected structure: nombre: missing (page: 2)"
    )


def test_legacy_filter_iteration_still_works(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    register_pages(mocked, base_url, make_page, medicine, 3, query={"nombre": "meto*"})
    found = [med.nregistro for med in client.medicamentos.get(filter=MedicamentosFilter().nombre.startswith("meto"))]
    assert found == ["0", "1", "2"]


# --- keyword arguments --------------------------------------------------------


def test_filter_and_keywords_cannot_be_mixed(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.medicamentos.get(MedicamentosFilter().nombre.equals("x"), nombre="y")
    assert info.value.parameter == "filter"
    assert "nombre" in str(info.value)
    assert len(mocked.calls) == 0


def test_keyword_values_are_type_checked(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.medicamentos.get(nombre=5)  # type: ignore[arg-type]  # wrong type is under test
    assert info.value.parameter == "nombre"
    assert len(mocked.calls) == 0


def test_no_arguments_send_only_the_page(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    # CIMA answers a bare GET /medicamentos with HTTP 204, so every page,
    # page 1 included, carries pagina and nothing else.
    total = 401
    for number in (1, 2, 3):
        start = (number - 1) * SIZE
        mocked.get(
            f"{base_url}/medicamentos",
            match=[matchers.query_param_matcher({"pagina": str(number)})],
            json=make_page(items_for(medicine, start, min(SIZE, total - start)), total=total, page=number),
        )
    assert numbers(client.medicamentos.get()) == list(range(total))
    assert requested_pages(mocked) == ["1", "2", "3"]
    assert [call.request.url for call in mocked.calls] == [
        f"{base_url}/medicamentos?pagina={number}" for number in (1, 2, 3)
    ]


# --- page-1 error rule --------------------------------------------------------


def test_failed_first_page_raises_the_original_error(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    no_sleep: list[float],
    cima_fixture: Callable[[str], Any],
) -> None:
    # Decision 2026-11-28: no result was returned yet, so the SDK error of
    # page 1 is raised unchanged instead of a PaginationError.
    mocked.get(f"{base_url}/medicamentos", status=500, json=cima_fixture("error_500_consulta.json"))
    results = client.medicamentos.get(nombre="metformina")
    with pytest.raises(HTTPStatusError) as info:
        list(results)
    assert not isinstance(info.value, PaginationError)
    assert info.value.status_code == 500
    assert info.value.endpoint == "medicamentos"
    # Decision 2026-11-28: a failed result keeps raising; get(...) again retries.
    with pytest.raises(HTTPStatusError) as again:
        list(results)
    assert again.value is info.value
    assert len(mocked.calls) == 4


def test_inconsistent_first_page_is_a_pagination_error(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    make_page: PageMaker,
    medicine: dict[str, Any],
) -> None:
    mocked.get(f"{base_url}/medicamentos", json=make_page(items_for(medicine, 0, 150), total=401, page=1))
    with pytest.raises(PaginationError) as info:
        client.medicamentos.get(nombre="metformina").first_page()
    assert (info.value.page, info.value.expected, info.value.received) == (1, 200, 150)


def test_repeated_page_in_a_filter_is_rejected_before_sending(
    client: AempsConn, mocked: responses.RequestsMock
) -> None:
    query = MedicamentosFilter().pagina.equals(1).pagina.equals(2)
    with pytest.raises(QueryValidationError) as info:
        client.medicamentos.get(query)
    assert info.value.parameter == "pagina"
    assert len(mocked.calls) == 0
