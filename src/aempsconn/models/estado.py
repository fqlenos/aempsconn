"""Model of the authorisation status of a medicine or presentation."""

from aempsconn._dates import CimaDatetime
from aempsconn.models.base import CimaModel

__all__ = ["EstadoModel"]


class EstadoModel(CimaModel):
    """Authorisation status dates, in Europe/Madrid.

    Attributes:
        aut: The authorisation date (CIMA may send ``null``).
        susp: The suspension date, if suspended.
        rev: The revocation date, if revoked.
    """

    aut: CimaDatetime | None = None
    susp: CimaDatetime | None = None
    rev: CimaDatetime | None = None
