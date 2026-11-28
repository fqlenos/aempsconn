"""Exact requests of ``registroCambios`` (O18)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from typing import Any

import pytest
import responses
from responses import matchers

from aempsconn import AempsConn, HTTPStatusError, QueryValidationError
from aempsconn._dates import MADRID
from aempsconn.enums import CambioRegistro, TipoCambio
from aempsconn.models import RegistroCambiosModel
from aempsconn.query import RegistroCambiosFilter

Loader = Callable[[str], Any]
PageMaker = Callable[..., dict[str, Any]]
Urls = Callable[[], list[str]]


@pytest.fixture
def page(cima_fixture: Loader, make_page: PageMaker) -> dict[str, Any]:
    items = cima_fixture("registro_cambios.json")["resultados"]
    return make_page(items, total=len(items), page=1)


@pytest.mark.parametrize(
    "fecha",
    [date(2023, 12, 20), datetime(2023, 12, 20, 10, 30), datetime(2023, 12, 20, 10, 30, tzinfo=MADRID), "20/12/2023"],
    ids=["date", "datetime", "aware-datetime", "str"],
)
def test_o18_fecha_is_sent_as_ddmmyyyy(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    page: dict[str, Any],
    fecha: date | str,
) -> None:
    mocked.get(
        f"{base_url}/registroCambios", match=[matchers.query_string_matcher("fecha=20/12/2023&pagina=1")], json=page
    )
    found = list(client.registro_cambios.get(fecha=fecha))
    assert all(isinstance(item, RegistroCambiosModel) for item in found)
    assert found[0].tipoCambio is TipoCambio.MODIFICADO
    assert found[0].cambios == [CambioRegistro.MATINF]
    assert sent_urls() == [f"{base_url}/registroCambios?fecha=20%2F12%2F2023&pagina=1"]


def test_o18_nregistro_is_repeated(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, page: dict[str, Any]
) -> None:
    # User Story 1, scenario 5.
    query = "fecha=01/11/2026&nregistro=51347&nregistro=62121&nregistro=69223&pagina=1"
    mocked.get(f"{base_url}/registroCambios", match=[matchers.query_string_matcher(query)], json=page)
    list(client.registro_cambios.get(fecha="01/11/2026", nregistro=["51347", "62121", "69223"]))
    assert sent_urls() == [
        f"{base_url}/registroCambios?fecha=01%2F11%2F2026&nregistro=51347&nregistro=62121&nregistro=69223&pagina=1"
    ]


def test_o18_single_nregistro_and_page(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_urls: Urls, page: dict[str, Any]
) -> None:
    body = {**page, "pagina": 2, "totalFilas": 200 + len(page["resultados"])}
    mocked.get(
        f"{base_url}/registroCambios",
        match=[matchers.query_string_matcher("fecha=01/11/2026&nregistro=51347&pagina=2")],
        json=body,
    )
    list(client.registro_cambios.get(fecha="01/11/2026", nregistro="51347", pagina=2))
    assert sent_urls() == [f"{base_url}/registroCambios?fecha=01%2F11%2F2026&nregistro=51347&pagina=2"]


@pytest.mark.parametrize(
    ("kwargs", "dsl"),
    [
        ({"fecha": "20/12/2023"}, lambda: RegistroCambiosFilter().fecha.equals("20/12/2023")),
        (
            {"fecha": date(2023, 12, 20), "nregistro": ["1", "2"]},
            lambda: RegistroCambiosFilter().fecha.equals("20/12/2023").nregistro.equals("1").nregistro.equals("2"),
        ),
        (
            {"fecha": "20/12/2023", "pagina": 2},
            lambda: RegistroCambiosFilter().fecha.equals("20/12/2023").pagina.equals(2),
        ),
    ],
    ids=["fecha", "nregistro", "pagina"],
)
def test_o18_dsl_and_keywords_send_identical_requests(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_urls: Urls,
    page: dict[str, Any],
    kwargs: dict[str, Any],
    dsl: Callable[[], RegistroCambiosFilter],
) -> None:
    number = kwargs.get("pagina", 1)
    body = {**page, "pagina": number, "totalFilas": (number - 1) * 200 + len(page["resultados"])}
    mocked.get(f"{base_url}/registroCambios", json=body)
    list(client.registro_cambios.get(**kwargs))
    list(client.registro_cambios.get(dsl()))
    keyword_url, dsl_url = sent_urls()
    assert keyword_url == dsl_url


def test_o18_missing_fecha_is_rejected(client: AempsConn, mocked: responses.RequestsMock) -> None:
    # D3: without fecha CIMA answers 204, so the call is rejected first.
    with pytest.raises(QueryValidationError) as keyword:
        client.registro_cambios.get(nregistro="1")  # type: ignore[call-overload]  # the missing argument is under test
    with pytest.raises(QueryValidationError) as legacy:
        client.registro_cambios.get(RegistroCambiosFilter().nregistro.equals("1"))
    assert keyword.value.parameter == legacy.value.parameter == "fecha"
    assert len(mocked.calls) == 0


@pytest.mark.parametrize("fecha", ["2026-11-20", "31/02/2026", "20/12/23", "", 20122023])
def test_o18_invalid_fecha_is_rejected(client: AempsConn, mocked: responses.RequestsMock, fecha: Any) -> None:
    # D24: CIMA answers a wrong format with HTTP 500.
    with pytest.raises(QueryValidationError) as info:
        client.registro_cambios.get(fecha=fecha)
    assert info.value.parameter == "fecha"
    assert len(mocked.calls) == 0


@pytest.mark.parametrize("nregistro", [[], ["1", ""], ["a b"], 51347])
def test_o18_invalid_nregistro_is_rejected(client: AempsConn, mocked: responses.RequestsMock, nregistro: Any) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.registro_cambios.get(fecha="01/01/2024", nregistro=nregistro)
    assert info.value.parameter == "nregistro"
    assert len(mocked.calls) == 0


def test_o18_server_date_error_is_reported(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, no_sleep: list[float], cima_fixture: Loader
) -> None:
    # Regression: the obsolete message-string check is gone; a server error is
    # reported as the HTTP error of page 1, unchanged.
    mocked.get(f"{base_url}/registroCambios", status=500, json=cima_fixture("error_500_fecha.json"))
    with pytest.raises(HTTPStatusError) as info:
        list(client.registro_cambios.get(fecha="01/01/2024"))
    assert info.value.status_code == 500
    assert "El formato de la fecha" in info.value.body_excerpt


def test_o18_records_with_any_message_parse(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, make_page: PageMaker
) -> None:
    # Regression: 1.1.1 raised KeyError for any record holding the text
    # "Es necesario indicar la fecha".
    item = {"nregistro": "1", "nombre": "Es necesario indicar la fecha", "cambio": ["otros"]}
    mocked.get(f"{base_url}/registroCambios", json=make_page([item], total=1, page=1))
    (found,) = client.registro_cambios.get(fecha="01/01/2024")
    assert found.nombre == "Es necesario indicar la fecha"
