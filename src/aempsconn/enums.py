"""Closed value sets documented by the CIMA REST API (v1.23).

Member values are the exact codes sent to or returned by CIMA. Member names are
English or keep the Spanish CIMA term when that is clearer.
"""

from enum import IntEnum, StrEnum

__all__ = [
    "CambioRegistro",
    "Contiene",
    "FormatoContenido",
    "Maestra",
    "Sust",
    "TipoCambio",
    "TipoDocSegmentado",
    "TipoDocumento",
    "TipoFoto",
    "TipoNota",
]


class Sust(IntEnum):
    """Special medicine types (CIMA ``sust``, "tipo de medicamento especial").

    Used to filter ``medicamentos`` by biological medicines, narrow therapeutic
    margin, special control, respiratory inhalation and similar categories.
    """

    BIOLOGICOS = 1
    ESTRECHO_MARGEN_PA = 2
    ESPECIAL_CONTROL = 3
    RESPIRATORIO_INHALATORIO = 4
    ESTRECHO_MARGEN_TERAPEUTICO = 5


class Maestra(IntEnum):
    """Master catalogues served by ``maestras`` (CIMA ``maestra``, "tabla maestra")."""

    PRINCIPIOS_ACTIVOS = 1
    FORMAS_FARMACEUTICAS = 3
    VIAS_ADMINISTRACION = 4
    LABORATORIOS = 6
    CODIGOS_ATC = 7
    PRINCIPIOS_ACTIVOS_SNOMED = 11
    FORMAS_FARMACEUTICAS_SIMPLIFICADAS_SNOMED = 13
    VIAS_ADMINISTRACION_SIMPLIFICADAS_SNOMED = 14
    MEDICAMENTOS = 15
    MEDICAMENTOS_COMERCIALIZADOS_SNOMED = 16


class TipoDocumento(IntEnum):
    """Document types attached to a medicine (CIMA ``tipo``, "tipo de documento").

    Ficha técnica (summary of product characteristics), prospecto (package
    leaflet), informe público de evaluación (public assessment report) and plan
    de gestión de riesgos (risk management plan).
    """

    FICHA_TECNICA = 1
    PROSPECTO = 2
    INFORME_PUBLICO_EVALUACION = 3
    PLAN_GESTION_RIESGOS = 4


class TipoDocSegmentado(IntEnum):
    """Documents available as sections (CIMA ``tipoDoc``, "documento segmentado").

    Only the ficha técnica (summary of product characteristics) and the
    prospecto (package leaflet) are segmented.
    """

    FICHA_TECNICA = 1
    PROSPECTO = 2


class FormatoContenido(StrEnum):
    """Response formats of the segmented document content ("formato del contenido").

    The value is the media type requested through the ``Accept`` header.
    """

    JSON = "application/json"
    HTML = "text/html"
    TEXT = "text/plain"


class Contiene(IntEnum):
    """Whether a technical sheet section must contain the text (CIMA ``contiene``).

    ``SI`` ("sí") requires the text to appear and ``NO`` requires it to be absent.
    """

    SI = 1
    NO = 2


class TipoNota(IntEnum):
    """Information note types (CIMA ``tipo``, "tipo de nota").

    The documented value is the safety note ("nota de seguridad").
    """

    SEGURIDAD = 1


class TipoCambio(IntEnum):
    """Kinds of change in the change log (CIMA ``tipoCambio``, "tipo de cambio").

    New medicine ("nuevo"), withdrawn ("baja") or modified ("modificado").
    """

    NUEVO = 1
    BAJA = 2
    MODIFICADO = 3


class CambioRegistro(StrEnum):
    """Changed areas reported by the change log (CIMA ``cambio``, "cambio en el registro").

    Authorisation status, marketing, package leaflet, technical sheet, supply
    problems, safety notes, information materials and other changes.
    """

    ESTADO = "estado"
    COMERC = "comerc"
    PROSP = "prosp"
    FT = "ft"
    PSUM = "psum"
    NOTAS_SEGURIDAD = "notasSeguridad"
    MATINF = "matinf"
    OTROS = "otros"


class TipoFoto(StrEnum):
    """Photo types attached to a medicine (CIMA ``tipo``, "tipo de foto").

    Photo of the packaging materials ("materiales de acondicionamiento") or of the
    pharmaceutical form ("forma farmacéutica").
    """

    MATERIALAS = "materialas"
    FORMAFARMAC = "formafarmac"
