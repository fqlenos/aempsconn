"""The enums carry exactly the codes documented in CIMA REST API v1.23."""

from enum import Enum, IntEnum, StrEnum

import pytest

from aempsconn.enums import (
    CambioRegistro,
    Contiene,
    FormatoContenido,
    Maestra,
    Sust,
    TipoCambio,
    TipoDocSegmentado,
    TipoDocumento,
    TipoFoto,
    TipoNota,
)

DOCUMENTED: dict[type[Enum], dict[str, int | str]] = {
    Sust: {
        "BIOLOGICOS": 1,
        "ESTRECHO_MARGEN_PA": 2,
        "ESPECIAL_CONTROL": 3,
        "RESPIRATORIO_INHALATORIO": 4,
        "ESTRECHO_MARGEN_TERAPEUTICO": 5,
    },
    Maestra: {
        "PRINCIPIOS_ACTIVOS": 1,
        "FORMAS_FARMACEUTICAS": 3,
        "VIAS_ADMINISTRACION": 4,
        "LABORATORIOS": 6,
        "CODIGOS_ATC": 7,
        "PRINCIPIOS_ACTIVOS_SNOMED": 11,
        "FORMAS_FARMACEUTICAS_SIMPLIFICADAS_SNOMED": 13,
        "VIAS_ADMINISTRACION_SIMPLIFICADAS_SNOMED": 14,
        "MEDICAMENTOS": 15,
        "MEDICAMENTOS_COMERCIALIZADOS_SNOMED": 16,
    },
    TipoDocumento: {
        "FICHA_TECNICA": 1,
        "PROSPECTO": 2,
        "INFORME_PUBLICO_EVALUACION": 3,
        "PLAN_GESTION_RIESGOS": 4,
    },
    TipoDocSegmentado: {"FICHA_TECNICA": 1, "PROSPECTO": 2},
    FormatoContenido: {
        "JSON": "application/json",
        "HTML": "text/html",
        "TEXT": "text/plain",
    },
    Contiene: {"SI": 1, "NO": 2},
    TipoNota: {"SEGURIDAD": 1},
    TipoCambio: {"NUEVO": 1, "BAJA": 2, "MODIFICADO": 3},
    CambioRegistro: {
        "ESTADO": "estado",
        "COMERC": "comerc",
        "PROSP": "prosp",
        "FT": "ft",
        "PSUM": "psum",
        "NOTAS_SEGURIDAD": "notasSeguridad",
        "MATINF": "matinf",
        "OTROS": "otros",
    },
    TipoFoto: {"MATERIALAS": "materialas", "FORMAFARMAC": "formafarmac"},
}


@pytest.mark.parametrize("enum", list(DOCUMENTED), ids=lambda enum: enum.__name__)
def test_members_match_the_documented_codes(enum: type[Enum]) -> None:
    assert {member.name: member.value for member in enum} == DOCUMENTED[enum]


@pytest.mark.parametrize("enum", list(DOCUMENTED), ids=lambda enum: enum.__name__)
def test_enums_compare_equal_to_their_wire_value(enum: type[Enum]) -> None:
    expected_base = StrEnum if isinstance(next(iter(DOCUMENTED[enum].values())), str) else IntEnum
    assert expected_base in enum.__mro__
    for member in enum:
        assert member == member.value
        assert enum(member.value) is member


def test_contiene_no_is_two() -> None:
    no: int = Contiene.NO
    si: int = Contiene.SI

    assert no == 2
    assert si == 1
    assert Contiene(2) is Contiene.NO


def test_wire_values_serialise_as_plain_strings() -> None:
    assert str(Maestra.LABORATORIOS.value) == "6"
    assert f"{FormatoContenido.HTML}" == "text/html"
    assert str(CambioRegistro.NOTAS_SEGURIDAD) == "notasSeguridad"


def test_unknown_codes_are_rejected() -> None:
    with pytest.raises(ValueError, match="2"):
        Maestra(2)
    with pytest.raises(ValueError, match="fotos"):
        CambioRegistro("fotos")
