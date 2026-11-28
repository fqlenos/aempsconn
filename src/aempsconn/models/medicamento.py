"""Models of medicines: search results and the detail."""

from aempsconn.models.atc import ATCModel
from aempsconn.models.base import CimaModel
from aempsconn.models.documento import DocumentoModel
from aempsconn.models.estado import EstadoModel
from aempsconn.models.excipiente import ExcipienteModel
from aempsconn.models.foto import FotoModel
from aempsconn.models.item import ItemModel
from aempsconn.models.presentacion import PresentacionModel
from aempsconn.models.principio_activo import PActivoModel

__all__ = ["MedicamentoBase", "MedicamentoModel", "MedicamentosModel"]


class MedicamentoBase(CimaModel):
    """Fields shared by every medicine record.

    Fields marked "observed" are returned by CIMA but not documented.

    Attributes:
        nregistro: The registration number.
        nombre: The medicine name.
        labtitular: The marketing authorisation holder.
        estado: The authorisation status.
        cpresc: The prescription conditions.
        comerc: Whether it is marketed.
        receta: Whether it needs a prescription.
        conduc: Whether it affects driving.
        triangulo: Whether it carries the black triangle (additional monitoring).
        huerfano: Whether it is an orphan medicine.
        biosimilar: Whether it is a biosimilar.
        nosustituible: The non-substitution category.
        psum: Whether it has supply problems.
        ema: Whether it was authorised through the EMA.
        notas: Whether it has safety notes.
        materialesInf: Whether it has informational materials.
        docs: The documents.
        fotos: The photos.
        viasAdministracion: The routes of administration.
        formaFarmaceutica: The pharmaceutical form.
        formaFarmaceuticaSimplificada: The simplified pharmaceutical form.
        dosis: The strength.
        labcomercializador: The marketing laboratory (observed).
        generico: Whether it is a generic (observed).
        vtm: The virtual therapeutic moiety (observed).
    """

    nregistro: str
    nombre: str
    labtitular: str | None = None
    estado: EstadoModel | None = None
    cpresc: str | None = None
    comerc: bool | None = None
    receta: bool | None = None
    conduc: bool | None = None
    triangulo: bool | None = None
    huerfano: bool | None = None
    biosimilar: bool | None = None
    nosustituible: ItemModel | None = None
    psum: bool | None = None
    ema: bool | None = None
    notas: bool | None = None
    materialesInf: bool | None = None
    docs: list[DocumentoModel] | None = None
    fotos: list[FotoModel] | None = None
    viasAdministracion: list[ItemModel] | None = None
    formaFarmaceutica: ItemModel | None = None
    formaFarmaceuticaSimplificada: ItemModel | None = None
    dosis: str | None = None
    labcomercializador: str | None = None
    generico: bool | None = None
    vtm: ItemModel | None = None


class MedicamentosModel(MedicamentoBase):
    """A medicine returned by the ``medicamentos`` and ``buscarEnFichaTecnica`` searches."""


class MedicamentoModel(MedicamentosModel):
    """The detail of one medicine returned by ``medicamento``.

    Attributes:
        pactivos: The active ingredients, as text.
        atcs: The ATC codes.
        principiosActivos: The active ingredients.
        excipientes: The excipients.
        presentaciones: The presentations.
    """

    pactivos: str | None = None
    atcs: list[ATCModel] | None = None
    principiosActivos: list[PActivoModel] | None = None
    excipientes: list[ExcipienteModel] | None = None
    presentaciones: list[PresentacionModel] | None = None
