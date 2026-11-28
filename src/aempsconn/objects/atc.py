"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.atc import ATCModel

__all__ = [
    "ATCModel",
]

warn_deprecated("aempsconn.objects.atc", "`aempsconn.models`")
