"""Model of a clinical description (``vmpp`` results)."""

from aempsconn.models.base import CimaModel

__all__ = ["DescripcionClinicaModel"]


class DescripcionClinicaModel(CimaModel):
    """A clinical description: a virtual medicinal product (VMP) and pack (VMPP).

    Attributes:
        vmp: The VMP identifier.
        vmpDesc: The VMP description.
        vmpp: The VMPP identifier.
        vmppDesc: The VMPP description.
        presComerc: The number of marketed presentations.
    """

    vmp: str | None = None
    vmpDesc: str | None = None
    vmpp: str | None = None
    vmppDesc: str | None = None
    presComerc: int | None = None
