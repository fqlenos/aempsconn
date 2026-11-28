"""Model of an active ingredient of a medicine."""

from pydantic import Field

from aempsconn.models.base import CimaModel

__all__ = ["PActivoModel"]


class PActivoModel(CimaModel):
    """An active ingredient of a medicine (``principiosActivos``).

    Attributes:
        pactivo_id: The active ingredient identifier (CIMA ``id``).
        codigo: The active ingredient code.
        nombre: The active ingredient name.
        cantidad: The amount.
        unidad: The unit of the amount.
        orden: The position in the list of active ingredients.
    """

    pactivo_id: int | None = Field(default=None, alias="id")
    codigo: str | None = None
    nombre: str | None = None
    cantidad: str | None = None
    unidad: str | None = None
    orden: int | None = None
