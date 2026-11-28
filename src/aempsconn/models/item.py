"""Model of a generic catalogue item (``maestras`` results and nested items)."""

from pydantic import Field

from aempsconn.models.base import CimaModel

__all__ = ["ItemModel"]


class ItemModel(CimaModel):
    """A catalogue item: an id, a code and a name, any of which may be missing.

    Items of some catalogues carry only ``nombre`` (for example the
    laboratories), and nested items such as ``formaFarmaceutica`` have no
    ``codigo``.

    Attributes:
        item_id: The item identifier (CIMA ``id``).
        codigo: The item code.
        nombre: The item name.
        idSpor: The SPOR identifier (observed, undocumented).
    """

    item_id: int | None = Field(default=None, alias="id")
    codigo: str | None = None
    nombre: str | None = None
    idSpor: str | None = None
