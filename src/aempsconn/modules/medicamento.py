"""Deprecated 1.1.1 module; use ``client.medicamento`` of :class:`aempsconn.AempsConn`."""

from aempsconn._compat import warn_deprecated
from aempsconn.resources.medicamento import Medicamento

__all__ = [
    "Medicamento",
]

warn_deprecated("aempsconn.modules.medicamento", "`client.medicamento`, an attribute of `aempsconn.AempsConn`")
