"""Smoke tests against the live CIMA API (network; opt-in with ``make live``).

They cover the main operations with one request each, using identifiers that
have been stable for years (nregistro 51347, national code 712729), and assert
types and non-empty results rather than exact data. The whole module stays
within a budget of 20 HTTP attempts, retries included, which the last test
checks. The tests are deselected by default and re-enable sockets only here.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import date, timedelta

import pytest

from aempsconn import AempsConn, CriterioFichaTecnica
from aempsconn.enums import Contiene, FormatoContenido, Maestra, TipoDocSegmentado
from aempsconn.models import (
    DescripcionClinicaModel,
    ItemModel,
    MedicamentoModel,
    MedicamentosModel,
    PresentacionDetalleModel,
    ProblemaSuministroModel,
    RegistroCambiosModel,
    SeccionModel,
)

pytestmark = [pytest.mark.live, pytest.mark.enable_socket]

REQUEST_BUDGET = 20
NREGISTRO = "51347"
CN = "712729"


class AttemptCounter(logging.Handler):
    """Counts the request attempts that the client logs at DEBUG level."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.attempts = 0

    def emit(self, record: logging.LogRecord) -> None:
        if isinstance(record.msg, str) and record.msg.startswith("%s %s params="):
            self.attempts += 1


@pytest.fixture(scope="module")
def counter() -> Iterator[AttemptCounter]:
    logger = logging.getLogger("aempsconn")
    handler = AttemptCounter()
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    yield handler
    logger.removeHandler(handler)
    logger.setLevel(level)


@pytest.fixture(scope="module")
def client(counter: AttemptCounter) -> Iterator[AempsConn]:
    with AempsConn() as instance:
        yield instance


def test_o1_medicamentos(client: AempsConn) -> None:
    page = client.medicamentos.get(nombre="aspirina", pagina=1).first_page()
    assert page.total > 0
    assert page.items
    assert all(isinstance(med, MedicamentosModel) and med.nregistro for med in page.items)


def test_o2_medicamento(client: AempsConn) -> None:
    med = client.medicamento.get(nregistro=NREGISTRO)
    assert isinstance(med, MedicamentoModel)
    assert med.nregistro == NREGISTRO
    assert med.nombre


def test_o3_buscar_en_ficha_tecnica(client: AempsConn) -> None:
    criterios = [CriterioFichaTecnica("4.1", "dolor", Contiene.SI)]
    page = client.buscar_en_ficha_tecnica.get(criterios, pagina=1).first_page()
    assert page.total > 0
    assert all(isinstance(med, MedicamentosModel) for med in page.items)


def test_o5_presentacion(client: AempsConn) -> None:
    presentation = client.presentacion.get(cn=CN)
    assert isinstance(presentation, PresentacionDetalleModel)
    assert presentation.cn == CN


def test_o6_psuministro(client: AempsConn) -> None:
    page = client.psuministro.get(pagina=1).first_page()
    assert page.total >= 0
    assert all(isinstance(problem, ProblemaSuministroModel) and problem.cn for problem in page.items)


def test_o8_vmpp(client: AempsConn) -> None:
    page = client.vmpp.get(practiv1="metformina", pagina=1).first_page()
    assert page.items
    assert all(isinstance(description, DescripcionClinicaModel) for description in page.items)


def test_o11_secciones(client: AempsConn) -> None:
    sections = client.doc_segmentado.secciones(TipoDocSegmentado.FICHA_TECNICA, nregistro=NREGISTRO)
    assert sections
    assert all(isinstance(section, SeccionModel) for section in sections)


def test_o12_contenido(client: AempsConn) -> None:
    sections = client.doc_segmentado.contenido(TipoDocSegmentado.FICHA_TECNICA, nregistro=NREGISTRO, seccion="4.1")
    assert sections
    assert all(isinstance(section, SeccionModel) for section in sections)
    text = client.doc_segmentado.contenido(
        TipoDocSegmentado.FICHA_TECNICA, nregistro=NREGISTRO, seccion="4.1", formato=FormatoContenido.TEXT
    )
    assert isinstance(text, str)
    assert text.strip()


def test_o13_ficha_tecnica_html(client: AempsConn) -> None:
    html = client.documentos.ficha_tecnica(NREGISTRO)
    assert "<" in html


def test_o17_maestras(client: AempsConn) -> None:
    page = client.maestras.get(maestra=Maestra.LABORATORIOS, nombre="cinfa", pagina=1).first_page()
    assert page.items
    assert all(isinstance(item, ItemModel) and item.nombre for item in page.items)


def test_o18_registro_cambios(client: AempsConn) -> None:
    page = client.registro_cambios.get(fecha=date.today() - timedelta(days=7), pagina=1).first_page()
    assert page.total >= 0
    assert all(isinstance(change, RegistroCambiosModel) and change.nregistro for change in page.items)


def test_request_budget(counter: AttemptCounter) -> None:
    assert counter.attempts <= REQUEST_BUDGET
