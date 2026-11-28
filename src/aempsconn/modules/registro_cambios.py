"""Deprecated 1.1.1 module; use ``client.registro_cambios`` of :class:`aempsconn.AempsConn`."""

from aempsconn._compat import warn_deprecated
from aempsconn.resources.registro_cambios import RegistroCambios

__all__ = [
    "RegistroCambios",
]

warn_deprecated(
    "aempsconn.modules.registro_cambios", "`client.registro_cambios`, an attribute of `aempsconn.AempsConn`"
)
