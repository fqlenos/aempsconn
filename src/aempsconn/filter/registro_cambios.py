"""Deprecated 1.1.1 module; use :mod:`aempsconn.query`."""

from aempsconn._compat import warn_deprecated
from aempsconn.query.registro_cambios import (
    Fecha,
    NumRegistro,
    Pagina,
    RegistroCambiosFilter,
)

__all__ = [
    "Fecha",
    "NumRegistro",
    "Pagina",
    "RegistroCambiosFilter",
]

warn_deprecated("aempsconn.filter.registro_cambios", "`aempsconn.query`")
