"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.seccion import SeccionModel

__all__ = [
    "SeccionModel",
]

warn_deprecated("aempsconn.objects.seccion", "`aempsconn.models`")
