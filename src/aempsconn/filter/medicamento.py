"""Deprecated 1.1.1 module; use :mod:`aempsconn.query`."""

from aempsconn._compat import warn_deprecated
from aempsconn.query.medicamento import (
    CodNacional,
    MedicamentoFilter,
    NumRegistro,
    Pagina,
)

__all__ = [
    "CodNacional",
    "MedicamentoFilter",
    "NumRegistro",
    "Pagina",
]

warn_deprecated("aempsconn.filter.medicamento", "`aempsconn.query`")
