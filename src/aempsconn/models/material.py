"""Model of the informational safety materials of a medicine."""

from aempsconn.models.base import CimaModel
from aempsconn.models.documento_material import DocumentoMaterialModel
from aempsconn.models.videos import VideoModel

__all__ = ["MaterialModel"]


class MaterialModel(CimaModel):
    """Informational safety materials for patients and professionals.

    The documentation describes one ``video`` URL, while CIMA returns a
    ``videos`` list; both are accepted.

    Attributes:
        titulo: The title of the materials.
        listaDocsPaciente: Documents for patients.
        listaDocsProfesional: Documents for healthcare professionals.
        video: The URL of a video (documented spelling).
        videos: The videos (observed spelling).
    """

    titulo: str | None = None
    listaDocsPaciente: list[DocumentoMaterialModel] | None = None
    listaDocsProfesional: list[DocumentoMaterialModel] | None = None
    video: str | None = None
    videos: list[VideoModel] | None = None
