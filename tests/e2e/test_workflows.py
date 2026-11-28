"""End-to-end workflows through the public API of the installed package.

The tests only use ``import aempsconn`` and its public modules, with HTTP mocked
by ``responses`` and answered from the recorded CIMA responses next to this
directory. They make no assumption about a ``src`` layout, so they also run from
outside the source tree against an installed wheel.
"""

from __future__ import annotations

import importlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import responses
from responses import matchers

import aempsconn
from aempsconn import (
    AempsConn,
    ClientClosedError,
    HTTPStatusError,
    PaginationError,
    QueryValidationError,
)
from aempsconn.enums import FormatoContenido, TipoDocSegmentado
from aempsconn.models import MedicamentoModel, MedicamentosModel, PresentacionDetalleModel, SeccionModel

pytestmark = pytest.mark.e2e

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "cima"
REST = "https://cima.aemps.es/cima/rest"
DOCUMENTS = "https://cima.aemps.es/cima/dochtml"


def recorded(name: str) -> Any:
    """Return a recorded CIMA response: decoded JSON, or the raw bytes of other files."""
    data = (FIXTURES / name).read_bytes()
    return json.loads(data) if name.endswith(".json") else data


def envelope(items: list[dict[str, Any]], total: int, page: int) -> dict[str, Any]:
    """Return a CIMA pagination envelope."""
    return {"totalFilas": total, "pagina": page, "tamanioPagina": 200, "resultados": items}


def numbered_medicines(total: int) -> list[dict[str, Any]]:
    """Return ``total`` copies of a recorded medicine with distinct registration numbers."""
    template = recorded("medicamentos.json")["resultados"][0]
    return [{**template, "nregistro": str(100000 + index)} for index in range(total)]


def query(params: dict[str, str]) -> Any:
    return matchers.query_param_matcher(params)


@pytest.fixture(autouse=True)
def _official_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AEMPSCONN_CIMA_BASE_URL", raising=False)


@pytest.fixture
def mocked() -> Iterator[responses.RequestsMock]:
    with responses.RequestsMock(assert_all_requests_are_fired=True) as mock:
        yield mock


def test_search_detail_presentations_and_documents(mocked: responses.RequestsMock) -> None:
    search = recorded("presentaciones.json")
    mocked.get(
        f"{REST}/medicamentos",
        match=[query({"nombre": "aspirina c", "comerc": "1", "pagina": "1"})],
        json=envelope([recorded("medicamento_nregistro_51347.json")], total=1, page=1),
    )
    mocked.get(
        f"{REST}/medicamento",
        match=[query({"nregistro": "51347"})],
        json=recorded("medicamento_nregistro_51347.json"),
    )
    mocked.get(
        f"{REST}/presentaciones",
        match=[query({"nregistro": "51347", "pagina": "1"})],
        json=envelope(search["resultados"], total=len(search["resultados"]), page=1),
    )
    mocked.get(f"{REST}/presentacion/712729", json=recorded("presentacion_712729.json"))
    mocked.get(
        f"{REST}/docSegmentado/secciones/1",
        match=[query({"nregistro": "51347"})],
        json=recorded("doc_secciones_1_51347.json"),
    )
    mocked.get(
        f"{REST}/docSegmentado/contenido/1",
        match=[query({"nregistro": "51347", "seccion": "4.1"}), matchers.header_matcher({"Accept": "text/plain"})],
        body=recorded("doc_contenido_1_51347_4.1.txt"),
        content_type="text/plain;charset=UTF-8",
    )
    mocked.get(
        f"{DOCUMENTS}/ft/51347/4.1/FichaTecnica.html",
        body=recorded("dochtml_ft_51347_4.1.html"),
        content_type="text/html;charset=UTF-8",
    )

    with AempsConn() as client:
        found = list(client.medicamentos.get(nombre="aspirina c", comerc=True))
        assert [type(med) for med in found] == [MedicamentosModel]
        detail = client.medicamento.get(nregistro=found[0].nregistro)
        assert isinstance(detail, MedicamentoModel)
        assert detail.presentaciones
        codes = [presentation.cn for presentation in client.presentaciones.get(nregistro=detail.nregistro)]
        assert codes == [item["cn"] for item in search["resultados"]]
        presentation = client.presentacion.get(cn=codes[0])
        assert isinstance(presentation, PresentacionDetalleModel)
        sections = client.doc_segmentado.secciones(TipoDocSegmentado.FICHA_TECNICA, nregistro=detail.nregistro)
        assert all(isinstance(section, SeccionModel) for section in sections)
        assert "4.1" in {section.seccion for section in sections}
        text = client.doc_segmentado.contenido(
            TipoDocSegmentado.FICHA_TECNICA, nregistro=detail.nregistro, seccion="4.1", formato=FormatoContenido.TEXT
        )
        assert isinstance(text, str)
        assert text
        html = client.documentos.ficha_tecnica(detail.nregistro, seccion="4.1")
        assert "<" in html
    assert len(mocked.calls) == 7


@pytest.mark.parametrize("max_workers", [1, 4])
def test_pagination_is_complete_and_ordered(mocked: responses.RequestsMock, max_workers: int) -> None:
    items = numbered_medicines(401)
    for page in (1, 2, 3):
        mocked.get(
            f"{REST}/medicamentos",
            match=[query({"nombre": "a*", "pagina": str(page)})],
            json=envelope(items[(page - 1) * 200 : page * 200], total=401, page=page),
        )
    with AempsConn(max_workers=max_workers) as client:
        result = client.medicamentos.get(nombre="a*")
        assert result.total == 401
        assert [med.nregistro for med in result] == [item["nregistro"] for item in items]
        pages = [(page.number, len(page.items)) for page in client.medicamentos.get(nombre="a*").pages()]
    assert pages == [(1, 200), (2, 200), (3, 1)]
    assert len(mocked.calls) == 6


def test_errors_surface_and_nothing_partial_is_returned(mocked: responses.RequestsMock) -> None:
    items = numbered_medicines(201)
    mocked.get(
        f"{REST}/medicamentos",
        match=[query({"nombre": "a*", "pagina": "1"})],
        json=envelope(items[:200], total=201, page=1),
    )
    mocked.get(
        f"{REST}/medicamentos",
        match=[query({"nombre": "a*", "pagina": "2"})],
        json=recorded("error_500_consulta.json"),
        status=500,
    )
    mocked.get(
        f"{REST}/medicamentos",
        match=[query({"nombre": "b*", "pagina": "1"})],
        json=recorded("error_500_consulta.json"),
        status=500,
    )
    mocked.get(f"{REST}/medicamento", match=[query({"nregistro": "00000"})], status=204)

    with AempsConn(retries=0) as client:
        with pytest.raises(PaginationError) as later:
            list(client.medicamentos.get(nombre="a*"))
        assert later.value.page == 2
        assert isinstance(later.value.__cause__, HTTPStatusError)
        with pytest.raises(HTTPStatusError) as first:
            list(client.medicamentos.get(nombre="b*"))
        assert first.value.status_code == 500
        assert "Error al realizar la consulta" in first.value.body_excerpt
        assert client.medicamento.get(nregistro="00000") is None
        with pytest.raises(QueryValidationError) as invalid:
            client.registro_cambios.get(fecha="2026-11-20")
        assert invalid.value.parameter == "fecha"
    with pytest.raises(ClientClosedError):
        client.medicamento.get(nregistro="51347")
    assert len(mocked.calls) == 4


def test_the_1_1_1_imports_still_work(mocked: responses.RequestsMock, monkeypatch: pytest.MonkeyPatch) -> None:
    mocked.get(
        f"{REST}/medicamentos",
        match=[query({"nombre": "meto*", "pagina": "1"})],
        json=envelope(recorded("medicamentos.json")["resultados"], total=3, page=1),
    )
    for name in ("aempsconn.aemps", "aempsconn.filter"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    with pytest.warns(DeprecationWarning, match="aempsconn.aemps"):
        legacy_client = importlib.import_module("aempsconn.aemps")
    with pytest.warns(DeprecationWarning, match="aempsconn.filter"):
        legacy_filter = importlib.import_module("aempsconn.filter")
    assert legacy_client.AempsConn is aempsconn.AempsConn
    aemps = legacy_client.AempsConn()
    names = [
        med.nombre
        for med in aemps.medicamentos.get(filter=legacy_filter.MedicamentosFilter().nombre.startswith(value="meto"))
    ]
    aemps.close()
    assert names == [item["nombre"] for item in recorded("medicamentos.json")["resultados"]]
