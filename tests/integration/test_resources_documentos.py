"""Exact requests of ``docSegmentado`` (O11, O12) and the ``dochtml`` documents (O13-O16)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import responses
from requests import PreparedRequest
from responses import matchers

from aempsconn import AempsConn, ConfigurationError, QueryValidationError, UnexpectedContentTypeError
from aempsconn.enums import FormatoContenido, TipoDocSegmentado
from aempsconn.models import SeccionModel

Loader = Callable[[str], Any]
Requests = Callable[[], list[PreparedRequest]]
DOCUMENTS_URL = "https://cima.aemps.es/cima/dochtml"


def accept(media_type: str) -> Any:
    return matchers.header_matcher({"Accept": media_type})


# --- O11 secciones ------------------------------------------------------------------


@pytest.mark.parametrize("tipo_doc", [TipoDocSegmentado.FICHA_TECNICA, 1])
def test_o11_lists_the_sections(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_requests: Requests,
    cima_fixture: Loader,
    tipo_doc: TipoDocSegmentado | int,
) -> None:
    body = cima_fixture("doc_secciones_1_51347.json")
    mocked.get(
        f"{base_url}/docSegmentado/secciones/1",
        match=[matchers.query_string_matcher("nregistro=51347"), accept("application/json")],
        json=body,
    )
    sections = client.doc_segmentado.secciones(tipo_doc, nregistro="51347")
    assert all(isinstance(section, SeccionModel) for section in sections)
    assert [section.seccion for section in sections] == [section["seccion"] for section in body]
    assert [request.url for request in sent_requests()] == [f"{base_url}/docSegmentado/secciones/1?nregistro=51347"]


def test_o11_leaflet_and_no_content(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(f"{base_url}/docSegmentado/secciones/2", status=204)
    assert client.doc_segmentado.secciones(TipoDocSegmentado.PROSPECTO, nregistro="51347") == []


@pytest.mark.parametrize(("tipo_doc", "nregistro", "parameter"), [(3, "1", "tipoDoc"), (1, "", "nregistro")])
def test_o11_invalid_values_are_rejected(
    client: AempsConn, mocked: responses.RequestsMock, tipo_doc: int, nregistro: str, parameter: str
) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.doc_segmentado.secciones(tipo_doc, nregistro=nregistro)
    assert info.value.parameter == parameter
    assert len(mocked.calls) == 0


# --- O12 contenido --------------------------------------------------------------------


def test_o12_json_returns_sections(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, sent_requests: Requests, cima_fixture: Loader
) -> None:
    body = cima_fixture("doc_contenido_1_51347_4.1.json")
    mocked.get(
        f"{base_url}/docSegmentado/contenido/1",
        match=[matchers.query_string_matcher("nregistro=51347&seccion=4.1"), accept("application/json")],
        json=body,
    )
    sections = client.doc_segmentado.contenido(TipoDocSegmentado.FICHA_TECNICA, nregistro="51347", seccion="4.1")
    assert [section.contenido for section in sections] == [section["contenido"] for section in body]
    assert [request.url for request in sent_requests()] == [
        f"{base_url}/docSegmentado/contenido/1?nregistro=51347&seccion=4.1"
    ]


def test_o12_text_returns_a_string(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    # User Story 1, scenario 2.
    body = cima_fixture("doc_contenido_1_51347_4.1.txt")
    mocked.get(
        f"{base_url}/docSegmentado/contenido/1",
        match=[matchers.query_string_matcher("nregistro=51347&seccion=4.1"), accept("text/plain")],
        body=body,
        content_type="text/plain;charset=UTF-8",
    )
    content = client.doc_segmentado.contenido(1, nregistro="51347", seccion="4.1", formato=FormatoContenido.TEXT)
    assert content == body.decode("utf-8")


def test_o12_html_returns_a_string(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    body = cima_fixture("doc_contenido_2_51347_1.html")
    mocked.get(
        f"{base_url}/docSegmentado/contenido/2",
        match=[matchers.query_string_matcher("nregistro=51347&seccion=1"), accept("text/html")],
        body=body,
        content_type="text/html;charset=UTF-8",
    )
    content = client.doc_segmentado.contenido(
        TipoDocSegmentado.PROSPECTO, nregistro="51347", seccion="1", formato=FormatoContenido.HTML
    )
    assert content.startswith("<div>")
    assert content == body.decode("utf-8")


@pytest.mark.parametrize("seccion", [None, ""])
def test_o12_without_section_returns_every_section(
    client: AempsConn,
    mocked: responses.RequestsMock,
    base_url: str,
    sent_requests: Requests,
    cima_fixture: Loader,
    seccion: str | None,
) -> None:
    body = cima_fixture("doc_contenido_1_51347_4.1.json")
    mocked.get(
        f"{base_url}/docSegmentado/contenido/1",
        match=[matchers.query_string_matcher("nregistro=51347")],
        json=body,
    )
    assert len(client.doc_segmentado.contenido(1, nregistro="51347", seccion=seccion)) == len(body)
    assert [request.url for request in sent_requests()] == [f"{base_url}/docSegmentado/contenido/1?nregistro=51347"]


def test_o12_empty_text_is_an_empty_string(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(f"{base_url}/docSegmentado/contenido/1", status=204)
    assert client.doc_segmentado.contenido(1, nregistro="1", formato=FormatoContenido.TEXT) == ""


def test_o12_wrong_content_type_is_an_error(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    mocked.get(f"{base_url}/docSegmentado/contenido/1", body="<p>x</p>", content_type="text/html")
    with pytest.raises(UnexpectedContentTypeError):
        client.doc_segmentado.contenido(1, nregistro="1", formato=FormatoContenido.TEXT)


@pytest.mark.parametrize(
    ("kwargs", "parameter"),
    [
        ({"seccion": "4 1"}, "seccion"),
        ({"formato": "application/xml"}, "formato"),
        ({"nregistro": "a b"}, "nregistro"),
    ],
)
def test_o12_invalid_values_are_rejected(
    client: AempsConn, mocked: responses.RequestsMock, kwargs: dict[str, Any], parameter: str
) -> None:
    arguments: dict[str, Any] = {"nregistro": "51347", **kwargs}
    with pytest.raises(QueryValidationError) as info:
        client.doc_segmentado.contenido(1, **arguments)
    assert info.value.parameter == parameter
    assert len(mocked.calls) == 0


# --- O13-O16 dochtml -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "seccion", "path"),
    [
        ("ficha_tecnica", None, "ft/51347/FichaTecnica.html"),
        ("ficha_tecnica", "4.1", "ft/51347/4.1/FichaTecnica.html"),
        ("prospecto", None, "p/51347/Prospecto.html"),
        ("prospecto", "1", "p/51347/1/Prospecto.html"),
    ],
    ids=["O13", "O14", "O15", "O16"],
)
def test_o13_to_o16_html_documents(
    client: AempsConn,
    mocked: responses.RequestsMock,
    sent_requests: Requests,
    cima_fixture: Loader,
    method: str,
    seccion: str | None,
    path: str,
) -> None:
    body = cima_fixture("dochtml_ft_51347_4.1.html")
    mocked.get(
        f"{DOCUMENTS_URL}/{path}",
        match=[matchers.query_string_matcher(""), accept("text/html")],
        body=body,
        content_type="text/html;charset=UTF-8",
    )
    document = getattr(client.documentos, method)("51347", seccion)
    assert isinstance(document, str)
    assert document == body.decode("utf-8")
    assert [request.url for request in sent_requests()] == [f"{DOCUMENTS_URL}/{path}"]


def test_documents_keyword_section(client: AempsConn, mocked: responses.RequestsMock) -> None:
    mocked.get(f"{DOCUMENTS_URL}/ft/51347/4.1/FichaTecnica.html", body="<p/>", content_type="text/html")
    assert client.documentos.ficha_tecnica("51347", seccion="4.1") == "<p/>"


def test_documents_empty_body_is_an_empty_string(client: AempsConn, mocked: responses.RequestsMock) -> None:
    mocked.get(f"{DOCUMENTS_URL}/p/1/Prospecto.html", status=204)
    assert client.documentos.prospecto("1") == ""


@pytest.mark.parametrize(
    ("nregistro", "seccion", "parameter"),
    [("../ft", None, "nregistro"), ("51347", "4/1", "seccion"), ("51347", "x", "seccion"), ("a b", None, "nregistro")],
)
def test_documents_reject_path_injection(
    client: AempsConn, mocked: responses.RequestsMock, nregistro: str, seccion: str | None, parameter: str
) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.documentos.ficha_tecnica(nregistro, seccion)
    assert info.value.parameter == parameter
    assert len(mocked.calls) == 0


def test_documents_url_is_derived_from_a_custom_official_layout(
    mocked: responses.RequestsMock, sent_requests: Requests
) -> None:
    mocked.get("http://localhost:8080/cima/dochtml/p/1/Prospecto.html", body="<p/>", content_type="text/html")
    with AempsConn(url="http://localhost:8080/cima/rest") as client:
        assert client.documentos.prospecto("1") == "<p/>"
    assert [request.url for request in sent_requests()] == ["http://localhost:8080/cima/dochtml/p/1/Prospecto.html"]


def test_documents_url_is_required_for_another_layout(mocked: responses.RequestsMock) -> None:
    with AempsConn(url="https://mirror.example/api") as client, pytest.raises(ConfigurationError):
        client.documentos.ficha_tecnica("1")
    mocked.get("https://docs.example/html/ft/1/FichaTecnica.html", body="<p/>", content_type="text/html")
    with AempsConn(url="https://mirror.example/api", documents_url="https://docs.example/html") as client:
        assert client.documentos.ficha_tecnica("1") == "<p/>"
