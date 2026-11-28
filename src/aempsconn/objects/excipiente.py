"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.excipiente import ExcipienteModel

__all__ = [
    "ExcipienteModel",
]

warn_deprecated("aempsconn.objects.excipiente", "`aempsconn.models`")
