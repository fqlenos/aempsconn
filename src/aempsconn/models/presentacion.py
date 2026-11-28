"""Models of presentations: nested in a medicine, list items and the detail."""

from aempsconn.models.atc import ATCModel
from aempsconn.models.base import CimaModel
from aempsconn.models.documento import DocumentoModel
from aempsconn.models.estado import EstadoModel
from aempsconn.models.excipiente import ExcipienteModel
from aempsconn.models.foto import FotoModel
from aempsconn.models.item import ItemModel
from aempsconn.models.principio_activo import PActivoModel

__all__ = ["PresentacionDetalleModel", "PresentacionModel", "PresentacionesModel"]


class PresentacionModel(CimaModel):
    """A presentation nested in a medicine (``presentaciones`` of ``medicamento``).

    Attributes:
        cn: The national code of the presentation.
        nombre: The presentation name.
        estado: The authorisation status.
        comerc: Whether it is marketed.
        psum: Whether it has supply problems.
    """

    cn: str
    nombre: str | None = None
    estado: EstadoModel | None = None
    comerc: bool | None = None
    psum: bool | None = None


class PresentacionesModel(CimaModel):
    """A presentation returned by the ``presentaciones`` search.

    Fields marked "observed" are returned by CIMA but not documented.

    Attributes:
        nregistro: The registration number of the medicine.
        cn: The national code of the presentation.
        nombre: The presentation name.
        pactivos: The active ingredients, as text.
        labtitular: The marketing authorisation holder.
        estado: The authorisation status.
        cpresc: The prescription conditions.
        comerc: Whether it is marketed.
        conduc: Whether it affects driving.
        triangulo: Whether it carries the black triangle (additional monitoring).
        huerfano: Whether it is an orphan medicine.
        ema: Whether it was authorised through the EMA.
        psum: Whether it has supply problems.
        docs: The documents.
        notas: Whether it has safety notes.
        labcomercializador: The marketing laboratory (observed).
        receta: Whether it needs a prescription (observed).
        generico: Whether it is a generic (observed).
        biosimilar: Whether it is a biosimilar (observed).
        nosustituible: The non-substitution category (observed).
        materialesInf: Whether it has informational materials (observed).
        fotos: The photos (observed).
        principiosActivos: The active ingredients (observed).
        excipientes: The excipients (observed).
        vtm: The virtual therapeutic moiety (observed).
        dcp: The clinical drug of the presentation (observed).
        dcpf: The clinical drug and pharmaceutical form (observed).
        envaseClinico: Whether it is a clinical pack (observed).
    """

    nregistro: str | None = None
    cn: str
    nombre: str
    pactivos: str | None = None
    labtitular: str | None = None
    estado: EstadoModel | None = None
    cpresc: str | None = None
    comerc: bool | None = None
    conduc: bool | None = None
    triangulo: bool | None = None
    huerfano: bool | None = None
    ema: bool | None = None
    psum: bool | None = None
    docs: list[DocumentoModel] | None = None
    notas: bool | None = None
    labcomercializador: str | None = None
    receta: bool | None = None
    generico: bool | None = None
    biosimilar: bool | None = None
    nosustituible: ItemModel | None = None
    materialesInf: bool | None = None
    fotos: list[FotoModel] | None = None
    principiosActivos: list[PActivoModel] | None = None
    excipientes: list[ExcipienteModel] | None = None
    vtm: ItemModel | None = None
    dcp: ItemModel | None = None
    dcpf: ItemModel | None = None
    envaseClinico: bool | None = None


class PresentacionDetalleModel(PresentacionesModel):
    """One presentation returned by ``presentacion/{cn}``.

    Attributes:
        atcs: The ATC codes (observed, undocumented).
    """

    atcs: list[ATCModel] | None = None
