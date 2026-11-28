"""Deprecated 1.1.1 package of the response models; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated

__all__: list[str] = []

warn_deprecated("aempsconn.objects", "`aempsconn.models`")
