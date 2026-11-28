"""Deprecated 1.1.1 module; use :mod:`aempsconn.models`."""

from aempsconn._compat import warn_deprecated
from aempsconn.models.videos import VideoModel

__all__ = [
    "VideoModel",
]

warn_deprecated("aempsconn.objects.videos", "`aempsconn.models`")
