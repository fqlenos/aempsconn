"""Deprecated 1.1.1 module; use ``client.notas`` of :class:`aempsconn.AempsConn`."""

from aempsconn._compat import warn_deprecated
from aempsconn.resources.notas import Notas

__all__ = [
    "Notas",
]

warn_deprecated("aempsconn.modules.notas", "`client.notas`, an attribute of `aempsconn.AempsConn`")
