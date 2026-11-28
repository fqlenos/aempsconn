"""Deprecated 1.1.1 module; use ``client.presentaciones`` of :class:`aempsconn.AempsConn`."""

from aempsconn._compat import warn_deprecated
from aempsconn.resources.presentaciones import Presentaciones

__all__ = [
    "Presentaciones",
]

warn_deprecated("aempsconn.modules.presentaciones", "`client.presentaciones`, an attribute of `aempsconn.AempsConn`")
