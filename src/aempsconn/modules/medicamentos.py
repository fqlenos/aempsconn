"""Deprecated 1.1.1 module; use ``client.medicamentos`` of :class:`aempsconn.AempsConn`."""

from aempsconn._compat import warn_deprecated
from aempsconn.resources.medicamentos import Medicamentos

__all__ = [
    "Medicamentos",
]

warn_deprecated("aempsconn.modules.medicamentos", "`client.medicamentos`, an attribute of `aempsconn.AempsConn`")
