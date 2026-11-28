"""Model of a photo of a medicine (``fotos``)."""

from pydantic import Field, HttpUrl

from aempsconn._dates import CimaDatetime
from aempsconn.enums import TipoFoto
from aempsconn.models.base import CimaModel

__all__ = ["FotoModel"]


class FotoModel(CimaModel):
    """A photo of the packaging materials or of the pharmaceutical form.

    Attributes:
        tipo: The photo type; an unknown value stays a plain ``str``.
        url: The URL of the image (not downloaded by the SDK).
        fecha: The date of the photo, in Europe/Madrid.
    """

    tipo: TipoFoto | str | None = Field(default=None, union_mode="left_to_right")
    url: HttpUrl | None = None
    fecha: CimaDatetime | None = None
