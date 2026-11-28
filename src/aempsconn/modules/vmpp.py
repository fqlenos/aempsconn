"""Deprecated 1.1.1 module; use ``client.vmpp`` of :class:`aempsconn.AempsConn`."""

from aempsconn._compat import warn_deprecated
from aempsconn.resources.vmpp import Vmpp

__all__ = [
    "Vmpp",
]

warn_deprecated("aempsconn.modules.vmpp", "`client.vmpp`, an attribute of `aempsconn.AempsConn`")
