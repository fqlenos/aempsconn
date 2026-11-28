"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.estado import EstadoModel

__all__ = [
    "EstadoModel",
]

warn_deprecated("aempsconn.objects.estado", "`aempsconn.models`")
