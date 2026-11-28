"""Filter object of the ``medicamento`` lookup (legacy chainable style)."""

from typing import ClassVar

from aempsconn._validation import Encoder, text
from aempsconn.query.operators import Filterable, Integer, Text

__all__ = ["CodNacional", "MedicamentoFilter", "NumRegistro", "Pagina"]


class CodNacional(Text["MedicamentoFilter"]):
    """National code of a presentation (``cn``)."""

    key = "cn"
    encoder: ClassVar[Encoder] = text(no_whitespace=True)


class NumRegistro(Text["MedicamentoFilter"]):
    """Registration number (``nregistro``)."""

    key = "nregistro"
    encoder: ClassVar[Encoder] = text(no_whitespace=True)


class Pagina(Integer["MedicamentoFilter"]):
    """Page number (``pagina``), kept for compatibility; the lookup is not paginated."""

    key = "pagina"


class MedicamentoFilter(Filterable):
    """Chainable filter of the ``medicamento`` lookup (by ``cn`` or ``nregistro``)."""

    @property
    def cn(self) -> CodNacional:
        """National code (``cn``)."""
        return CodNacional(instance=self)

    @property
    def nregistro(self) -> NumRegistro:
        """Registration number (``nregistro``)."""
        return NumRegistro(instance=self)

    @property
    def pagina(self) -> Pagina:
        """Page number (``pagina``)."""
        return Pagina(instance=self)
