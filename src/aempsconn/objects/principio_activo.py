"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.principio_activo import PActivoModel

__all__ = [
    "PActivoModel",
]

warn_deprecated("aempsconn.objects.principio_activo", "`aempsconn.models`")
