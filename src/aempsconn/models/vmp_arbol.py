"""Models of the tree view of clinical descriptions (``vmpp`` with ``modoArbol``).

CIMA returns this shape when ``modoArbol`` is set; it is observed and not
documented, so every field is optional.
"""

from aempsconn.models.base import CimaModel

__all__ = ["VmpArbolModel", "VmppArbolItemModel"]


class VmppArbolItemModel(CimaModel):
    """A virtual medicinal product pack (VMPP) in the tree view (observed, undocumented).

    Attributes:
        idVmpp: The VMPP identifier.
        vmpp: The VMPP description.
    """

    idVmpp: str | None = None
    vmpp: str | None = None


class VmpArbolModel(CimaModel):
    """A virtual medicinal product (VMP) with its packs (observed, undocumented).

    Attributes:
        idVmp: The VMP identifier.
        vmp: The VMP description.
        vmpps: The packs of this VMP.
    """

    idVmp: str | None = None
    vmp: str | None = None
    vmpps: list[VmppArbolItemModel] | None = None
