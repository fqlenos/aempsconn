"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.foto import FotoModel

__all__ = [
    "FotoModel",
]

warn_deprecated("aempsconn.objects.foto", "`aempsconn.models`")
