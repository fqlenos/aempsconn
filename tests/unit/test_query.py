"""Unit tests for the chainable filter objects and the technical sheet criteria."""

from __future__ import annotations

from datetime import date

import pytest

from aempsconn import CriterioFichaTecnica, QueryValidationError
from aempsconn.enums import Contiene, Maestra, Sust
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
from aempsconn.query.operators import Filter, Filterable


def test_chained_filters_keep_the_call_order() -> None:
    query = MedicamentosFilter().nombre.equals("metformina").comercializado.equals(True).pagina.equals(2)
    assert query.payload == [("nombre", "metformina"), ("comerc", "1"), ("pagina", "2")]


def test_contains_and_startswith_add_wildcards() -> None:
    assert MedicamentosFilter().nombre.contains("formina").payload == [("nombre", "*formina*")]
    assert MedicamentosFilter().nombre.startswith("meto").payload == [("nombre", "meto*")]
    # The 1.1.1 README uses startswith("") to list every medicine.
    assert MedicamentosFilter().nombre.startswith("").payload == [("nombre", "*")]


def test_bool_equals_false_still_sends_zero() -> None:
    assert MedicamentosFilter().comercializado.equals(False).payload == [("comerc", "0")]
    assert MedicamentosFilter().estupefaciente.equals(False).payload == [("estupefaciente", "0")]
    assert MaestrasFilter().en_uso.equals(False).payload == [("enuso", "0")]


def test_maestras_id_is_sent_as_documented() -> None:
    # D21: the documented spelling is Id.
    query = MaestrasFilter().maestra.equals(Maestra.LABORATORIOS).id.equals(3)
    assert query.payload == [("maestra", "6"), ("Id", "3")]


@pytest.mark.parametrize(
    ("build", "parameter"),
    [
        (lambda: MedicamentosFilter().sust.equals(9), "sust"),
        (lambda: MedicamentosFilter().pagina.equals(0), "pagina"),
        (lambda: MedicamentosFilter().nombre.equals(""), "nombre"),
        (lambda: MedicamentosFilter().num_pactivo.equals("dos"), "npactiv"),
        (lambda: MedicamentosFilter().id_pactivo1.equals("x1"), "idpractiv1"),
        (lambda: MedicamentosFilter().cod_nacional.equals("71 27"), "cn"),
        (lambda: MedicamentosFilter().triangulo.equals("yes"), "triangulo"),  # type: ignore[arg-type]  # wrong type is under test
        (lambda: MaestrasFilter().maestra.equals(2), "maestra"),
        (lambda: RegistroCambiosFilter().fecha.equals("2026-11-20"), "fecha"),
        (lambda: RegistroCambiosFilter().fecha.equals("31/02/2026"), "fecha"),
        (lambda: PresentacionesFilter().vmp.equals("abc"), "vmp"),
        (lambda: VmppFilter().id_pactivo1.contains("1"), "idpractiv1"),
        (lambda: NotaFilter().nregistro.equals("a b"), "nregistro"),
        (lambda: MaterialFilter().nregistro.equals(""), "nregistro"),
        (lambda: MedicamentoFilter().nregistro.equals("1 2"), "nregistro"),
    ],
)
def test_filter_values_are_validated_like_keywords(build: object, parameter: str) -> None:
    assert callable(build)
    with pytest.raises(QueryValidationError) as info:
        build()
    assert info.value.parameter == parameter
    # QueryValidationError is a ValueError, as the 1.1.1 date check raised.
    assert isinstance(info.value, ValueError)


def test_dates_accept_date_objects() -> None:
    assert RegistroCambiosFilter().fecha.equals(date(2023, 12, 20)).payload == [("fecha", "20/12/2023")]


def test_enum_members_are_accepted() -> None:
    assert MedicamentosFilter().sust.equals(Sust.BIOLOGICOS).payload == [("sust", "1")]


def test_registro_cambios_nregistro_can_repeat() -> None:
    query = RegistroCambiosFilter().fecha.equals("01/01/2024").nregistro.equals("1").nregistro.equals("2")
    assert query.payload == [("fecha", "01/01/2024"), ("nregistro", "1"), ("nregistro", "2")]


def test_filters_are_independent() -> None:
    first = MedicamentosFilter().nombre.equals("a")
    second = MedicamentosFilter()
    assert first.payload == [("nombre", "a")]
    assert second.payload == []


def test_filter_payload_converts_booleans() -> None:
    # Filter objects built by hand, as in 1.1.1, still encode booleans as 0/1.
    assert Filterable(query=[Filter(key="comerc", value=True)]).payload == [("comerc", "1")]


def test_every_filter_property_names_its_cima_parameter() -> None:
    expected = {
        MedicamentosFilter: {
            "nombre": "nombre",
            "laboratorio": "laboratorio",
            "pactivo1": "practiv1",
            "pactivo2": "practiv2",
            "id_pactivo1": "idpractiv1",
            "id_pactivo2": "idpractiv2",
            "cod_nacional": "cn",
            "atc": "atc",
            "num_registro": "nregistro",
            "num_pactivo": "npactiv",
            "triangulo": "triangulo",
            "huerfano": "huerfano",
            "biosimilar": "biosimilar",
            "sust": "sust",
            "vmp": "vmp",
            "comercializado": "comerc",
            "autorizado": "autorizados",
            "receta": "receta",
            "estupefaciente": "estupefaciente",
            "psicotropo": "psicotropo",
            "estuopsico": "estuopsico",
            "pagina": "pagina",
        },
        MedicamentoFilter: {"cn": "cn", "nregistro": "nregistro", "pagina": "pagina"},
        PresentacionesFilter: {
            "cn": "cn",
            "nregistro": "nregistro",
            "vmp": "vmp",
            "vmpp": "vmpp",
            "id_pactivo1": "idpractiv1",
            "comercializado": "comerc",
            "estupefaciente": "estupefaciente",
            "psicotropo": "psicotropo",
            "estuopsico": "estuopsico",
            "pagina": "pagina",
        },
        VmppFilter: {
            "pactivo1": "practiv1",
            "id_pactivo1": "idpractiv1",
            "dosis": "dosis",
            "forma": "forma",
            "atc": "atc",
            "nombre": "nombre",
            "modo_arbol": "modoArbol",
            "pagina": "pagina",
        },
        VmppArbolFilter: {
            "pactivo1": "practiv1",
            "id_pactivo1": "idpractiv1",
            "dosis": "dosis",
            "forma": "forma",
            "atc": "atc",
            "nombre": "nombre",
            "pagina": "pagina",
        },
        MaestrasFilter: {
            "maestra": "maestra",
            "nombre": "nombre",
            "id": "Id",
            "codigo": "codigo",
            "estupefaciente": "estupefaciente",
            "psicotropo": "psicotropo",
            "estuopsico": "estuopsico",
            "en_uso": "enuso",
            "pagina": "pagina",
        },
        RegistroCambiosFilter: {"fecha": "fecha", "nregistro": "nregistro", "pagina": "pagina"},
        NotaFilter: {"nregistro": "nregistro"},
        MaterialFilter: {"nregistro": "nregistro"},
    }
    for filter_class, properties in expected.items():
        instance = filter_class()
        for name, key in properties.items():
            operator = getattr(instance, name)
            assert operator.key == key, (filter_class.__name__, name)
            assert operator.instance is instance


# --- CriterioFichaTecnica ----------------------------------------------------------


@pytest.mark.parametrize(
    ("contiene", "wire"),
    [(Contiene.SI, 1), (Contiene.NO, 2), (True, 1), (False, 2), (1, 1), (2, 2)],
)
def test_criterio_serialises_contiene(contiene: Contiene | bool, wire: int) -> None:
    criterio = CriterioFichaTecnica(seccion="4.1", texto="acidez", contiene=contiene)
    assert criterio.to_json() == {"seccion": "4.1", "texto": "acidez", "contiene": wire}
    assert isinstance(criterio.contiene, Contiene)


@pytest.mark.parametrize("seccion", ["1", "4.1", "4.1.2", "10", "10.3"])
def test_criterio_accepts_sections(seccion: str) -> None:
    assert CriterioFichaTecnica(seccion, "x", Contiene.SI).seccion == seccion


@pytest.mark.parametrize("seccion", ["0", "11", "4.1.2.3", "4.", "", "a", " 4.1", 4])
def test_criterio_rejects_bad_sections(seccion: object) -> None:
    with pytest.raises(QueryValidationError) as info:
        CriterioFichaTecnica(seccion, "x", Contiene.SI)  # type: ignore[arg-type]  # invalid input is under test
    assert info.value.parameter == "seccion"


@pytest.mark.parametrize("seccion", ["\u0664.\u0661", "4.\u0661", "1\u0660", "\uff14.1"])
def test_criterio_rejects_sections_with_non_ascii_digits(seccion: str) -> None:
    with pytest.raises(QueryValidationError) as info:
        CriterioFichaTecnica(seccion, "x", Contiene.SI)
    assert info.value.parameter == "seccion"


def test_date_filter_rejects_non_ascii_digits() -> None:
    with pytest.raises(QueryValidationError) as info:
        RegistroCambiosFilter().fecha.equals("2\u0660/12/2026")
    assert info.value.parameter == "fecha"


@pytest.mark.parametrize("texto", ["", "   ", None])
def test_criterio_rejects_blank_text(texto: object) -> None:
    with pytest.raises(QueryValidationError) as info:
        CriterioFichaTecnica("4.1", texto, Contiene.SI)  # type: ignore[arg-type]  # invalid input is under test
    assert info.value.parameter == "texto"


@pytest.mark.parametrize("contiene", [0, 3, "1", None])
def test_criterio_rejects_unknown_contiene(contiene: object) -> None:
    # D6: 0 (in the PDF attribute table) makes CIMA fail with HTTP 500.
    with pytest.raises(QueryValidationError) as info:
        CriterioFichaTecnica("4.1", "x", contiene)  # type: ignore[arg-type]  # invalid input is under test
    assert info.value.parameter == "contiene"


def test_criterio_is_frozen() -> None:
    criterio = CriterioFichaTecnica("4.1", "x", True)
    with pytest.raises(AttributeError):
        criterio.texto = "y"  # type: ignore[misc]  # mutation of a frozen dataclass is under test


def test_tree_mode_returns_a_tree_filter_sharing_the_query() -> None:
    query = VmppFilter().nombre.equals("x")
    tree = query.modo_arbol.equals(True)
    assert isinstance(tree, VmppArbolFilter)
    tree.pagina.equals(2)
    assert query.payload == tree.payload == [("nombre", "x"), ("modoArbol", "1"), ("pagina", "2")]


def test_tree_mode_false_keeps_the_filter() -> None:
    query = VmppFilter()
    assert query.modo_arbol.equals(False) is query
    assert query.payload == [("modoArbol", "0")]


def test_tree_filter_built_directly_requests_the_tree() -> None:
    assert VmppArbolFilter().payload == [("modoArbol", "1")]
    assert VmppArbolFilter().nombre.equals("x").payload == [("modoArbol", "1"), ("nombre", "x")]


def test_tree_mode_value_is_validated() -> None:
    with pytest.raises(QueryValidationError) as info:
        VmppFilter().modo_arbol.equals("1")  # type: ignore[call-overload]  # wrong type is under test
    assert info.value.parameter == "modoArbol"


def test_tree_filter_does_not_repeat_the_flag() -> None:
    tree = VmppArbolFilter(query=[Filter(key="nombre", value="x"), Filter(key="modoArbol", value="1")])
    assert tree.payload == [("nombre", "x"), ("modoArbol", "1")]


@pytest.mark.parametrize("digits", [4301, 5000])
def test_raw_filter_with_a_huge_integer_is_rejected(digits: int) -> None:
    query = MedicamentosFilter(query=[Filter(key="pagina", value=10 ** (digits - 1))])
    with pytest.raises(QueryValidationError) as info:
        _ = query.payload
    assert info.value.parameter == "pagina"
    assert info.value.accepted == "an integer of at most 18 digits"


@pytest.mark.parametrize("digits", [4301, 5000])
def test_integer_operators_reject_huge_values(digits: int) -> None:
    with pytest.raises(QueryValidationError) as info:
        MedicamentosFilter().pagina.equals(10 ** (digits - 1))
    assert info.value.parameter == "pagina"
