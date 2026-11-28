"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.documento import DocumentoModel

__all__ = [
    "DocumentoModel",
]

warn_deprecated("aempsconn.objects.documento", "`aempsconn.models`")
