"""Model of an excipient of a medicine."""

from pydantic import Field

from aempsconn.models.base import CimaModel

__all__ = ["ExcipienteModel"]


class ExcipienteModel(CimaModel):
    """An excipient of a medicine.

    Attributes:
        excipiente_id: The excipient identifier (CIMA ``id``).
        nombre: The excipient name.
        cantidad: The amount.
        unidad: The unit of the amount.
        orden: The position in the list of excipients.
    """

    excipiente_id: int | None = Field(default=None, alias="id")
    nombre: str | None = None
    cantidad: str | None = None
    unidad: str | None = None
    orden: int | None = None
