"""Deprecated 1.1.1 module; use :mod:`aempsconn.query`."""

from aempsconn._compat import warn_deprecated
from aempsconn.query.material import (
    MaterialFilter,
    NumRegistro,
)

__all__ = [
    "MaterialFilter",
    "NumRegistro",
]

warn_deprecated("aempsconn.filter.material", "`aempsconn.query`")
