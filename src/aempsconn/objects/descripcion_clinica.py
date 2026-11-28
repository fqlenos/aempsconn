"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.descripcion_clinica import DescripcionClinicaModel

__all__ = [
    "DescripcionClinicaModel",
]

warn_deprecated("aempsconn.objects.descripcion_clinica", "`aempsconn.models`")
