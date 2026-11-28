"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.presentacion import (
    PresentacionesModel,
    PresentacionModel,
)

__all__ = [
    "PresentacionModel",
    "PresentacionesModel",
]

warn_deprecated("aempsconn.objects.presentacion", "`aempsconn.models`")
