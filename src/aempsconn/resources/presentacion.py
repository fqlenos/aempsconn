"""Resource of the ``presentacion/{cn}`` operation (one presentation)."""

from aempsconn._validation import path_segment, require
from aempsconn.models.presentacion import PresentacionDetalleModel
from aempsconn.resources.base import Resource, parse_object

__all__ = ["Presentacion"]


class Presentacion(Resource):
    """Detail of one presentation by national code (``GET presentacion/{cn}``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL (the code is appended)."""
        return "presentacion"

    def parse_result(self, data: object) -> PresentacionDetalleModel:
        """Parse the presentation object returned by CIMA."""
        return parse_object(PresentacionDetalleModel, data)

    def get(self, *, cn: str) -> PresentacionDetalleModel | None:
        """Look up one presentation.

        Args:
            cn: National code of the presentation.

        Returns:
            The presentation, or ``None`` when CIMA has none (HTTP 204).

        Raises:
            QueryValidationError: If ``cn`` is missing, empty or contains
                whitespace, ``/``, ``?`` or ``#``. Nothing is sent.
        """
        require("cn", cn)
        path = f"{self.endpoint}/{path_segment('cn', cn)}"
        return self._get_item(path, None, self.parse_result)
