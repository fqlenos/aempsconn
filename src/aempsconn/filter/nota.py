"""Deprecated 1.1.1 module; use :mod:`aempsconn.query`."""

from aempsconn._compat import warn_deprecated
from aempsconn.query.nota import (
    NotaFilter,
    NumRegistro,
)

__all__ = [
    "NotaFilter",
    "NumRegistro",
]

warn_deprecated("aempsconn.filter.nota", "`aempsconn.query`")
