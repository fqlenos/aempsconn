"""Model of a supply problem of a presentation (``psuministro``)."""

from aempsconn._dates import CimaDatetime
from aempsconn.models.base import CimaModel

__all__ = ["ProblemaSuministroModel"]


class ProblemaSuministroModel(CimaModel):
    """A supply problem of a presentation.

    Attributes:
        cn: The national code of the presentation.
        nombre: The presentation name.
        fini: The start date of the problem, in Europe/Madrid.
        ffin: The expected end date, in Europe/Madrid.
        observ: Observations.
        activo: Whether the problem is still active.
        tipoProblemaSuministro: The kind of problem (observed, undocumented;
            its codes are not documented, so it stays an ``int``).
    """

    cn: str
    nombre: str | None = None
    fini: CimaDatetime | None = None
    ffin: CimaDatetime | None = None
    observ: str | None = None
    activo: bool | None = None
    tipoProblemaSuministro: int | None = None
