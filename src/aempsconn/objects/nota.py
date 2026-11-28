"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.nota import NotaModel

__all__ = [
    "NotaModel",
]

warn_deprecated("aempsconn.objects.nota", "`aempsconn.models`")
