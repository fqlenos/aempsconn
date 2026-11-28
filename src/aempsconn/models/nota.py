"""Model of a safety note of a medicine."""

from pydantic import AliasChoices, Field, HttpUrl

from aempsconn._dates import CimaDatetime
from aempsconn.enums import TipoNota
from aempsconn.models.base import CimaModel

__all__ = ["NotaModel"]


class NotaModel(CimaModel):
    """An information note about a medicine.

    The reference is returned as ``referencia``; the documented spelling
    ``ref`` is also accepted.

    Attributes:
        tipo: The note type; an unknown code stays a plain ``int``.
        num: The note number.
        referencia: The note reference (CIMA ``referencia`` or ``ref``).
        asunto: The subject.
        fecha: The publication date, in Europe/Madrid.
        url: The URL of the note.
    """

    tipo: TipoNota | int | None = Field(default=None, union_mode="left_to_right")
    num: str | None = None
    referencia: str | None = Field(default=None, validation_alias=AliasChoices("referencia", "ref"))
    asunto: str | None = None
    fecha: CimaDatetime | None = None
    url: HttpUrl | None = None
