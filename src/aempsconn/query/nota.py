"""Filter object of the ``notas`` lookup (legacy chainable style)."""

from typing import ClassVar

from aempsconn._validation import Encoder, text
from aempsconn.query.operators import Filterable, Text

__all__ = ["NotaFilter", "NumRegistro"]


class NumRegistro(Text["NotaFilter"]):
    """Registration number (``nregistro``)."""

    key = "nregistro"
    encoder: ClassVar[Encoder] = text(no_whitespace=True)


class NotaFilter(Filterable):
    """Chainable filter of the ``notas`` lookup (sent as ``notas?nregistro=``)."""

    @property
    def nregistro(self) -> NumRegistro:
        """Registration number (``nregistro``)."""
        return NumRegistro(instance=self)
