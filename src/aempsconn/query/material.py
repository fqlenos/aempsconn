"""Filter object of the ``materiales`` lookup (legacy chainable style)."""

from typing import ClassVar

from aempsconn._validation import Encoder, text
from aempsconn.query.operators import Filterable, Text

__all__ = ["MaterialFilter", "NumRegistro"]


class NumRegistro(Text["MaterialFilter"]):
    """Registration number (``nregistro``)."""

    key = "nregistro"
    encoder: ClassVar[Encoder] = text(no_whitespace=True)


class MaterialFilter(Filterable):
    """Chainable filter of the ``materiales`` lookup (sent as ``materiales?nregistro=``)."""

    @property
    def nregistro(self) -> NumRegistro:
        """Registration number (``nregistro``)."""
        return NumRegistro(instance=self)
