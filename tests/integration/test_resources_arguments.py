"""Missing identifiers and filters of the wrong class are rejected before any request."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import responses

from aempsconn import AempsConn, QueryValidationError
from aempsconn.enums import Maestra, TipoDocSegmentado
from aempsconn.query import (
    MaestrasFilter,
    MaterialFilter,
    MedicamentoFilter,
    MedicamentosFilter,
    NotaFilter,
    PresentacionesFilter,
    RegistroCambiosFilter,
    VmppArbolFilter,
    VmppFilter,
)
from aempsconn.query.operators import Filter

# Values typed as Any reach the SDK the way untyped callers would pass them.
MISSING: Any = None

Call = Callable[[AempsConn], object]

# --- missing identifiers ------------------------------------------------------------


@pytest.mark.parametrize(
    ("call", "parameter"),
    [
        pytest.param(lambda client: client.notas.get(), "nregistro", id="notas"),
        pytest.param(lambda client: client.notas.get(nregistro=MISSING), "nregistro", id="notas-none"),
        pytest.param(lambda client: client.materiales.get(), "nregistro", id="materiales"),
        pytest.param(lambda client: client.materiales.get(nregistro=MISSING), "nregistro", id="materiales-none"),
        pytest.param(lambda client: client.documentos.ficha_tecnica(MISSING), "nregistro", id="ficha-tecnica"),
        pytest.param(lambda client: client.documentos.prospecto(MISSING, "1"), "nregistro", id="prospecto"),
        pytest.param(lambda client: client.presentacion.get(cn=MISSING), "cn", id="presentacion"),
        pytest.param(
            lambda client: client.doc_segmentado.secciones(TipoDocSegmentado.FICHA_TECNICA, nregistro=MISSING),
            "nregistro",
            id="secciones",
        ),
        pytest.param(
            lambda client: client.doc_segmentado.contenido(TipoDocSegmentado.PROSPECTO, nregistro=MISSING),
            "nregistro",
            id="contenido",
        ),
    ],
)
def test_a_missing_identifier_is_required(
    client: AempsConn, mocked: responses.RequestsMock, call: Call, parameter: str
) -> None:
    with pytest.raises(QueryValidationError) as info:
        call(client)
    assert info.value.message == f"{parameter} is required"
    assert info.value.parameter == parameter
    assert str(info.value).startswith(f"{parameter} is required (parameter: {parameter}; accepted: ")
    assert len(mocked.calls) == 0


# --- legacy filters of the wrong class ------------------------------------------------

WRONG: Any = NotaFilter().nregistro.equals("51347")


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        pytest.param(lambda client: client.medicamentos.get(WRONG), "MedicamentosFilter", id="medicamentos"),
        pytest.param(lambda client: client.medicamento.get(WRONG), "MedicamentoFilter", id="medicamento"),
        pytest.param(
            lambda client: client.presentaciones.get(filter=WRONG), "PresentacionesFilter", id="presentaciones"
        ),
        pytest.param(lambda client: client.vmpp.get(WRONG), "VmppFilter or VmppArbolFilter", id="vmpp"),
        pytest.param(lambda client: client.maestras.get(WRONG), "MaestrasFilter", id="maestras"),
        pytest.param(lambda client: client.registro_cambios.get(WRONG), "RegistroCambiosFilter", id="registro-cambios"),
        pytest.param(
            lambda client: client.materiales.get(MedicamentosFilter().num_registro.equals("51347")),
            "MaterialFilter",
            id="materiales",
        ),
        pytest.param(
            lambda client: client.notas.get(MaterialFilter().nregistro.equals("51347")),
            "NotaFilter",
            id="notas",
        ),
        pytest.param(lambda client: client.medicamentos.get({"nombre": "metformina"}), "MedicamentosFilter", id="dict"),
    ],
)
def test_a_filter_of_another_class_is_rejected(
    client: AempsConn, mocked: responses.RequestsMock, call: Call, expected: str
) -> None:
    with pytest.raises(QueryValidationError) as info:
        call(client)
    assert info.value.message.startswith(f"the filter must be a {expected}, not a ")
    assert info.value.parameter == "filter"
    assert info.value.accepted is not None
    assert "aempsconn.query." in info.value.accepted
    assert len(mocked.calls) == 0


def test_the_message_names_both_classes(client: AempsConn, mocked: responses.RequestsMock) -> None:
    with pytest.raises(QueryValidationError) as info:
        client.medicamentos.get(WRONG)
    assert str(info.value) == (
        "the filter must be a MedicamentosFilter, not a NotaFilter "
        "(parameter: filter; accepted: aempsconn.query.MedicamentosFilter)"
    )
    assert len(mocked.calls) == 0


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(
            lambda client: client.medicamentos.get(MedicamentosFilter().nombre.equals("x")), id="medicamentos"
        ),
        pytest.param(
            lambda client: client.medicamento.get(MedicamentoFilter().nregistro.equals("1")), id="medicamento"
        ),
        pytest.param(
            lambda client: client.presentaciones.get(PresentacionesFilter().cn.equals("1")), id="presentaciones"
        ),
        pytest.param(lambda client: client.vmpp.get(VmppFilter().nombre.equals("x")), id="vmpp"),
        pytest.param(
            lambda client: client.vmpp.get(VmppFilter().nombre.equals("x").modo_arbol.equals(True)), id="vmpp-tree"
        ),
        pytest.param(lambda client: client.vmpp.get(VmppArbolFilter()), id="vmpp-tree-direct"),
        pytest.param(
            lambda client: client.maestras.get(MaestrasFilter().maestra.equals(Maestra.LABORATORIOS)), id="maestras"
        ),
        pytest.param(
            lambda client: client.registro_cambios.get(RegistroCambiosFilter().fecha.equals("01/01/2024")),
            id="registro-cambios",
        ),
        pytest.param(lambda client: client.notas.get(NotaFilter().nregistro.equals("1")), id="notas"),
        pytest.param(lambda client: client.materiales.get(MaterialFilter().nregistro.equals("1")), id="materiales"),
    ],
)
def test_the_matching_filter_class_is_accepted(client: AempsConn, call: Call) -> None:
    # Building the result sends nothing yet; the class check passed.
    call(client)


# --- very long numbers ----------------------------------------------------------------


@pytest.mark.parametrize("digits", [4301, 5000])
def test_long_page_numbers_are_rejected_before_any_request(
    client: AempsConn, mocked: responses.RequestsMock, digits: int
) -> None:
    long_page: Any = "9" * digits
    calls: list[Call] = [
        lambda client: client.medicamentos.get(nombre="x", pagina=long_page),
        lambda client: client.psuministro.get(pagina=long_page),
        lambda client: client.medicamentos.get(MedicamentosFilter(query=[Filter(key="pagina", value=long_page)])),
    ]
    for call in calls:
        with pytest.raises(QueryValidationError) as info:
            call(client)
        assert info.value.parameter == "pagina"
        assert info.value.accepted is not None
        assert "at most 18 digits" in info.value.accepted
    assert len(mocked.calls) == 0


def test_leading_zeros_of_a_filter_page_are_not_significant(
    client: AempsConn, mocked: responses.RequestsMock, base_url: str
) -> None:
    mocked.get(
        f"{base_url}/medicamentos",
        match=[responses.matchers.query_param_matcher({"pagina": "2"})],
        json={"totalFilas": 201, "pagina": 2, "tamanioPagina": 200, "resultados": [{"nregistro": "1", "nombre": "x"}]},
    )
    query = MedicamentosFilter(query=[Filter(key="pagina", value="0" * 5000 + "2")])
    assert [med.nregistro for med in client.medicamentos.get(query)] == ["1"]
