"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.documento_material import DocumentoMaterialModel

__all__ = [
    "DocumentoMaterialModel",
]

warn_deprecated("aempsconn.objects.documento_material", "`aempsconn.models`")
