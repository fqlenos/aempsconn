"""Private HTTP layer: transport, retry policy and pagination.

Nothing in this package is public API except the names re-exported by
:mod:`aempsconn` (``RetryPolicy``, ``PagedResult`` and ``Page``).
"""

from .pagination import Page, PagedResult
from .retry import RetryPolicy
from .transport import Transport, TransportResponse

__all__ = ["Page", "PagedResult", "RetryPolicy", "Transport", "TransportResponse"]
