"""Model of a video of the informational materials (observed, undocumented)."""

from pydantic import HttpUrl

from aempsconn._dates import CimaDatetime
from aempsconn.models.base import CimaModel

__all__ = ["VideoModel"]


class VideoModel(CimaModel):
    """A video of the informational safety materials (observed, undocumented).

    Attributes:
        titulo: The video title.
        url: The URL of the page that shows the video.
        video: The URL of the video file.
        fecha: The publication date, in Europe/Madrid.
    """

    titulo: str | None = None
    url: HttpUrl | None = None
    video: HttpUrl | None = None
    fecha: CimaDatetime | None = None
