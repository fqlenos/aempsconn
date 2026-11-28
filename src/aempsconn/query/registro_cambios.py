"""Filter object of the ``registroCambios`` search (legacy chainable style)."""

from typing import ClassVar

from aempsconn._validation import Encoder, text
from aempsconn.query.operators import Date, Filterable, Integer, Text

__all__ = ["Fecha", "NumRegistro", "Pagina", "RegistroCambiosFilter"]


class Fecha(Date["RegistroCambiosFilter"]):
    """Start date of the changes (``fecha``, sent as ``dd/mm/yyyy``)."""

    key = "fecha"


class NumRegistro(Text["RegistroCambiosFilter"]):
    """Registration number (``nregistro``); may be added several times."""

    key = "nregistro"
    encoder: ClassVar[Encoder] = text(no_whitespace=True)


class Pagina(Integer["RegistroCambiosFilter"]):
    """Page number (``pagina``); only that page is requested."""

    key = "pagina"


class RegistroCambiosFilter(Filterable):
    """Chainable filter of the ``registroCambios`` search; ``fecha`` is required."""

    @property
    def fecha(self) -> Fecha:
        """Start date (``fecha``)."""
        return Fecha(instance=self)

    @property
    def nregistro(self) -> NumRegistro:
        """Registration number (``nregistro``)."""
        return NumRegistro(instance=self)

    @property
    def pagina(self) -> Pagina:
        """Page number (``pagina``)."""
        return Pagina(instance=self)
