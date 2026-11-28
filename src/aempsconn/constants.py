"""Shared constants for the aempsconn package."""

from collections.abc import Collection
from enum import StrEnum

from pydantic import ConfigDict


class HttpMethods(StrEnum):
    """HTTP methods supported by the client."""

    GET = "GET"
    POST = "POST"


CONFIG_DICT = ConfigDict(
    use_enum_values=True,
    from_attributes=True,
    validate_assignment=True,
    arbitrary_types_allowed=True,
)

# Retry values of the 1.1.1 HTTP adapter, kept for reference. The client does not
# use them: its retry defaults are defined by aempsconn.http.retry.RetryPolicy.
TOTAL_RETRIES: int = 3
BACKOFF_FACTOR: float = 0.1
BACKOFF_MAX: float = 180.0
STATUS_FORCE_LIST: Collection[int] = {500, 501, 502, 503, 504, 520, 525}

# CIMA paginated JSON field names (Spanish API contract).
TOTAL_VALUES = "totalFilas"
PAGE_SIZE = "tamanioPagina"
RESULTS = "resultados"
PAGE = "pagina"
