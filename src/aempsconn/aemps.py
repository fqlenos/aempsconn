"""Deprecated 1.1.1 import path of the client; use ``from aempsconn import AempsConn``."""

from aempsconn._compat import warn_deprecated
from aempsconn.client import AempsConn

__all__ = ["AempsConn"]

warn_deprecated("aempsconn.aemps", "`aempsconn`")
