"""Typed usage of the public API; mypy checks the overload return types.

Each call runs against a mocked response, and ``typing.assert_type`` makes
mypy fail when an overload resolves to another type.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any, assert_type

import responses
from pydantic import HttpUrl

from aempsconn import AempsConn, CriterioFichaTecnica, Page, PagedResult
from aempsconn.enums import Contiene, FormatoContenido, Maestra, TipoDocSegmentado
from aempsconn.models import (
    DescripcionClinicaModel,
    ItemModel,
    MaterialModel,
    MedicamentoModel,
    MedicamentosModel,
    NotaModel,
    PresentacionDetalleModel,
    PresentacionesModel,
    ProblemaSuministroModel,
    RegistroCambiosModel,
    SeccionModel,
    VmpArbolModel,
)
from aempsconn.query import MaterialFilter, MedicamentoFilter, NotaFilter, VmppArbolFilter, VmppFilter

Loader = Callable[[str], Any]
EMPTY_PAGE = {"totalFilas": 0, "pagina": 1, "tamanioPagina": 200, "resultados": []}


def test_lookups_return_a_model_or_none(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    mocked.get(f"{base_url}/medicamento", json=cima_fixture("medicamento_nregistro_51347.json"))
    mocked.get(f"{base_url}/presentacion/712729", status=204)
    mocked.get(f"{base_url}/materiales/62121", json=[])
    medicine = assert_type(client.medicamento.get(nregistro="51347"), MedicamentoModel | None)
    assert medicine is not None
    assert_type(client.presentacion.get(cn="712729"), PresentacionDetalleModel | None)
    assert_type(client.materiales.get(nregistro="62121"), MaterialModel | None)


def test_legacy_lookups_return_iterators(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    mocked.get(f"{base_url}/medicamento", json=cima_fixture("medicamento_nregistro_51347.json"))
    mocked.get(f"{base_url}/notas", json=cima_fixture("notas_69223.json"))
    mocked.get(f"{base_url}/materiales", json=[])
    medicines = assert_type(
        client.medicamento.get(MedicamentoFilter().nregistro.equals("1")), Iterator[MedicamentoModel]
    )
    notes = assert_type(client.notas.get(NotaFilter().nregistro.equals("1")), Iterator[list[NotaModel]])
    materials = assert_type(client.materiales.get(MaterialFilter().nregistro.equals("1")), Iterator[MaterialModel])
    assert [len(list(medicines)), len(list(notes)), len(list(materials))] == [1, 1, 0]


def test_lists_return_paged_results(client: AempsConn, mocked: responses.RequestsMock, base_url: str) -> None:
    for path in ("medicamentos", "presentaciones", "psuministro", "vmpp", "maestras", "registroCambios"):
        mocked.get(f"{base_url}/{path}", json=EMPTY_PAGE)
    mocked.post(f"{base_url}/buscarEnFichaTecnica", json=EMPTY_PAGE)
    mocked.get(f"{base_url}/notas/1", json=[])
    results: list[PagedResult[Any]] = [
        assert_type(client.medicamentos.get(nombre="x"), PagedResult[MedicamentosModel]),
        assert_type(
            client.buscar_en_ficha_tecnica.get([CriterioFichaTecnica("4.1", "x", Contiene.SI)]),
            PagedResult[MedicamentosModel],
        ),
        assert_type(client.presentaciones.get(cn="1"), PagedResult[PresentacionesModel]),
        assert_type(client.psuministro.get(), PagedResult[ProblemaSuministroModel]),
        assert_type(client.vmpp.get(nombre="x"), PagedResult[DescripcionClinicaModel]),
        assert_type(client.vmpp.get(nombre="x", modoArbol=True), PagedResult[VmpArbolModel]),
        assert_type(client.maestras.get(maestra=Maestra.LABORATORIOS), PagedResult[ItemModel]),
        assert_type(client.registro_cambios.get(fecha="01/01/2024"), PagedResult[RegistroCambiosModel]),
    ]
    first: Page[MedicamentosModel] = results[0].first_page()
    assert first.total == 0
    assert all(list(result) == [] for result in results)
    assert_type(client.notas.get(nregistro="1"), list[NotaModel])


def test_documents_return_sections_or_text(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    mocked.get(f"{base_url}/docSegmentado/secciones/1", json=cima_fixture("doc_secciones_1_51347.json"))
    mocked.get(
        f"{base_url}/docSegmentado/contenido/1",
        match=[responses.matchers.header_matcher({"Accept": "application/json"})],
        json=cima_fixture("doc_contenido_1_51347_4.1.json"),
    )
    mocked.get(
        f"{base_url}/docSegmentado/contenido/1",
        match=[responses.matchers.header_matcher({"Accept": "text/plain"})],
        body="texto",
        content_type="text/plain",
    )
    mocked.get(
        f"{base_url}/docSegmentado/contenido/1",
        match=[responses.matchers.header_matcher({"Accept": "text/html"})],
        body="<p>x</p>",
        content_type="text/html",
    )
    mocked.get("https://cima.aemps.es/cima/dochtml/ft/1/FichaTecnica.html", body="<p/>", content_type="text/html")
    tipo = TipoDocSegmentado.FICHA_TECNICA
    assert_type(client.doc_segmentado.secciones(tipo, nregistro="1"), list[SeccionModel])
    assert_type(client.doc_segmentado.contenido(tipo, nregistro="1"), list[SeccionModel])
    assert_type(client.doc_segmentado.contenido(tipo, nregistro="1", formato=FormatoContenido.JSON), list[SeccionModel])
    text = assert_type(client.doc_segmentado.contenido(tipo, nregistro="1", formato=FormatoContenido.TEXT), str)
    html = assert_type(client.doc_segmentado.contenido(tipo, nregistro="1", formato=FormatoContenido.HTML), str)
    assert (text, html) == ("texto", "<p>x</p>")
    assert_type(client.documentos.ficha_tecnica("1"), str)


def test_legacy_vmpp_filter_type_follows_the_tree_mode(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str, cima_fixture: Loader
) -> None:
    mocked.get(f"{base_url}/vmpp", json=cima_fixture("vmpp_modo_arbol.json") | {"totalFilas": 2})
    mocked.get(f"{base_url}/vmpp", json=cima_fixture("vmpp.json") | {"totalFilas": 3})
    tree_query = assert_type(VmppFilter().nombre.contains("metformina").modo_arbol.equals(True), VmppArbolFilter)
    chained = assert_type(tree_query.pagina.equals(1), VmppArbolFilter)
    trees = assert_type(client.vmpp.get(chained), PagedResult[VmpArbolModel])
    assert all(isinstance(item, VmpArbolModel) for item in trees)
    plain = assert_type(VmppFilter().nombre.equals("x").modo_arbol.equals(False), VmppFilter)
    descriptions = assert_type(client.vmpp.get(plain), PagedResult[DescripcionClinicaModel])
    assert all(isinstance(item, DescripcionClinicaModel) for item in descriptions)


def test_legacy_vmpp_filter_with_a_runtime_flag_is_a_union() -> None:
    def query(tree: bool) -> VmppFilter | VmppArbolFilter:
        return assert_type(VmppFilter().modo_arbol.equals(tree), VmppFilter | VmppArbolFilter)

    assert isinstance(query(True), VmppArbolFilter)
    assert isinstance(query(False), VmppFilter)


def test_the_client_accepts_a_pydantic_url_as_in_1_1_1() -> None:
    # mypy accepts HttpUrl for ``url`` without an ignore; it is converted to a string.
    with AempsConn(url=HttpUrl("https://mirror.example/cima/rest/")) as client:
        assert client._config.base_url == "https://mirror.example/cima/rest"
        assert client._config.documents_url == "https://mirror.example/cima/dochtml"
