"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.item import ItemModel

__all__ = [
    "ItemModel",
]

warn_deprecated("aempsconn.objects.item", "`aempsconn.models`")
