"""Model of an entry of the change registry (``registroCambios``)."""

from typing import Annotated

from pydantic import AliasChoices, Field

from aempsconn._dates import CimaDatetime
from aempsconn.enums import CambioRegistro, TipoCambio
from aempsconn.models.base import CimaModel

__all__ = ["RegistroCambiosModel"]

_Cambio = Annotated[CambioRegistro | str, Field(union_mode="left_to_right")]


class RegistroCambiosModel(CimaModel):
    """A change to a medicine in the registry.

    CIMA returns the changed areas as ``cambio``; the documented spelling
    ``cambios`` is also accepted, and :attr:`cambios` reads the same value.

    Attributes:
        nregistro: The registration number of the medicine.
        fecha: The date of the change, in Europe/Madrid.
        tipoCambio: The kind of change; an unknown code stays a plain ``int``.
        cambio: The changed areas; an unknown value stays a plain ``str``.
        nombre: The medicine name (observed, undocumented).
        labtitular: The marketing authorisation holder (observed, undocumented).
    """

    nregistro: str
    fecha: CimaDatetime | None = None
    tipoCambio: TipoCambio | int | None = Field(default=None, union_mode="left_to_right")
    cambio: list[_Cambio] | None = Field(default=None, validation_alias=AliasChoices("cambio", "cambios"))
    nombre: str | None = None
    labtitular: str | None = None

    @property
    def cambios(self) -> list[CambioRegistro | str] | None:
        """The changed areas under their documented name (same as :attr:`cambio`)."""
        return self.cambio
