"""Deprecated 1.1.1 module; use ``client.materiales`` of :class:`aempsconn.AempsConn`."""

from aempsconn._compat import warn_deprecated
from aempsconn.resources.material import Material

__all__ = [
    "Material",
]

warn_deprecated("aempsconn.modules.material", "`client.materiales`, an attribute of `aempsconn.AempsConn`")
