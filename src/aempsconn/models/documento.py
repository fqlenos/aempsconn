"""Model of a document attached to a medicine (``docs``)."""

from pydantic import Field, HttpUrl

from aempsconn._dates import CimaDatetime
from aempsconn.enums import TipoDocumento
from aempsconn.models.base import CimaModel

__all__ = ["DocumentoModel"]


class DocumentoModel(CimaModel):
    """A document of a medicine: technical sheet, leaflet, report or plan.

    Attributes:
        tipo: The document type; an unknown code stays a plain ``int``.
        url: The URL of the PDF document (not downloaded by the SDK).
        secc: Whether the document is available by sections.
        url_html: The URL of the HTML version (CIMA ``urlHtml``).
        fecha: The date of the document, in Europe/Madrid.
    """

    tipo: TipoDocumento | int | None = Field(default=None, union_mode="left_to_right")
    url: HttpUrl | None = None
    secc: bool | None = None
    url_html: HttpUrl | None = Field(default=None, alias="urlHtml")
    fecha: CimaDatetime | None = None
