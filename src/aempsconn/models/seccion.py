"""Model of a section of a segmented document (``docSegmentado``)."""

from aempsconn.models.base import CimaModel

__all__ = ["SeccionModel"]


class SeccionModel(CimaModel):
    """A section of a technical sheet or leaflet.

    Attributes:
        seccion: The section number, for example ``"4.1"``.
        titulo: The section title.
        orden: The position of the section in the document.
        contenido: The section content as HTML (absent when only the list of
            sections was requested).
    """

    seccion: str
    titulo: str | None = None
    orden: int | None = None
    contenido: str | None = None
