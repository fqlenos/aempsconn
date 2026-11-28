"""Model of a document of the informational materials."""

from pydantic import HttpUrl

from aempsconn._dates import CimaDatetime
from aempsconn.models.base import CimaModel

__all__ = ["DocumentoMaterialModel"]


class DocumentoMaterialModel(CimaModel):
    """A document of the informational safety materials.

    Attributes:
        nombre: The document name.
        url: The URL of the document (not downloaded by the SDK).
        fecha: The publication date, in Europe/Madrid.
    """

    nombre: str | None = None
    url: HttpUrl | None = None
    fecha: CimaDatetime | None = None
