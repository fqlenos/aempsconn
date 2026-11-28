"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.problema_suministro import ProblemaSuministroModel

__all__ = [
    "ProblemaSuministroModel",
]

warn_deprecated("aempsconn.objects.problema_suministro", "`aempsconn.models`")
