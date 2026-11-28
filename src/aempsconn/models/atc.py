"""Model of an ATC classification code (``atcs`` of a medicine)."""

from aempsconn.models.base import CimaModel

__all__ = ["ATCModel"]


class ATCModel(CimaModel):
    """An ATC (Anatomical Therapeutic Chemical) code of a medicine.

    Attributes:
        codigo: The ATC code.
        nombre: The description of the code.
        nivel: The level of the code in the ATC hierarchy.
    """

    codigo: str | None = None
    nombre: str | None = None
    nivel: int | None = None
