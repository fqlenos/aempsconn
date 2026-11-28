"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.registro_cambios import RegistroCambiosModel

__all__ = [
    "RegistroCambiosModel",
]

warn_deprecated("aempsconn.objects.registro_cambios", "`aempsconn.models`")
