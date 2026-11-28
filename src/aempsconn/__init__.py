"""aempsconn — Python SDK for the AEMPS CIMA REST API."""

import logging

from aempsconn.client import AempsConn
from aempsconn.config import Timeout
from aempsconn.exceptions import (
    AempsConnError,
    CimaConnectionError,
    CimaTimeoutError,
    ClientClosedError,
    ConfigurationError,
    HTTPStatusError,
    PaginationError,
    QueryValidationError,
    RedirectError,
    ResponseDecodeError,
    ResponseError,
    ResponseTooLargeError,
    ResponseValidationError,
    TransportError,
    UnexpectedContentTypeError,
)
from aempsconn.http.pagination import Page, PagedResult
from aempsconn.http.retry import RetryPolicy
from aempsconn.http.transport import PACKAGE_VERSION
from aempsconn.query.ficha_tecnica import CriterioFichaTecnica

# The library logs through the "aempsconn" logger and leaves handler
# configuration to the application.
logging.getLogger("aempsconn").addHandler(logging.NullHandler())

__version__ = PACKAGE_VERSION

__all__ = [
    "AempsConn",
    "AempsConnError",
    "CimaConnectionError",
    "CimaTimeoutError",
    "ClientClosedError",
    "ConfigurationError",
    "CriterioFichaTecnica",
    "HTTPStatusError",
    "Page",
    "PagedResult",
    "PaginationError",
    "QueryValidationError",
    "RedirectError",
    "ResponseDecodeError",
    "ResponseError",
    "ResponseTooLargeError",
    "ResponseValidationError",
    "RetryPolicy",
    "Timeout",
    "TransportError",
    "UnexpectedContentTypeError",
    "__version__",
]
