"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.material import MaterialModel

__all__ = [
    "MaterialModel",
]

warn_deprecated("aempsconn.objects.material", "`aempsconn.models`")
