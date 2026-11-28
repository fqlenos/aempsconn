"""Resource of the ``docSegmentado`` operations (documents by sections)."""

from typing import Literal, overload

from aempsconn._validation import Encoder, build_params, enum_param, require, text
from aempsconn.enums import FormatoContenido, TipoDocSegmentado
from aempsconn.models.seccion import SeccionModel
from aempsconn.resources.base import Resource, is_empty, parse_list

__all__ = ["DocSegmentado"]

PARAMETERS: dict[str, Encoder] = {
    "nregistro": text(no_whitespace=True),
    "seccion": text(no_whitespace=True),
}
"""Documented query parameters of ``docSegmentado``."""

_NREGISTRO_ACCEPTED = "non-empty text without whitespace"
_TIPO_DOC = enum_param(TipoDocSegmentado)
_FORMATO = enum_param(FormatoContenido)


class DocSegmentado(Resource):
    """Sections of the technical sheet and the leaflet (``GET docSegmentado/...``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "docSegmentado"

    def parse_result(self, data: object) -> list[SeccionModel]:
        """Parse the list of sections returned by CIMA."""
        return parse_list(SeccionModel, data)

    def _path(self, operation: str, tipo_doc: object) -> str:
        (code,) = _TIPO_DOC("tipoDoc", tipo_doc)
        return f"{self.endpoint}/{operation}/{code}"

    def _sections(self, path: str, params: list[tuple[str, str]]) -> list[SeccionModel]:
        payload = self._get_json(path, params)
        if is_empty(payload):
            return []
        return self._parser(self.parse_result, "GET", path)(payload)

    def secciones(self, tipo_doc: TipoDocSegmentado | int, *, nregistro: str) -> list[SeccionModel]:
        """List the sections of a document, without their content.

        Args:
            tipo_doc: The document: technical sheet (1) or leaflet (2).
            nregistro: Registration number of the medicine.

        Returns:
            The sections, in document order (empty when there are none).

        Raises:
            QueryValidationError: If a value is not accepted. Nothing is sent.
        """
        require("nregistro", nregistro, _NREGISTRO_ACCEPTED)
        path = self._path("secciones", tipo_doc)
        return self._sections(path, build_params(PARAMETERS, {"nregistro": nregistro}))

    @overload
    def contenido(
        self,
        tipo_doc: TipoDocSegmentado | int,
        *,
        nregistro: str,
        seccion: str | None = None,
        formato: Literal[FormatoContenido.JSON] = FormatoContenido.JSON,
    ) -> list[SeccionModel]: ...

    @overload
    def contenido(
        self,
        tipo_doc: TipoDocSegmentado | int,
        *,
        nregistro: str,
        seccion: str | None = None,
        formato: Literal[FormatoContenido.HTML, FormatoContenido.TEXT],
    ) -> str: ...

    def contenido(
        self,
        tipo_doc: TipoDocSegmentado | int,
        *,
        nregistro: str,
        seccion: str | None = None,
        formato: FormatoContenido = FormatoContenido.JSON,
    ) -> list[SeccionModel] | str:
        """Return the content of one section, or of every section, of a document.

        Args:
            tipo_doc: The document: technical sheet (1) or leaflet (2).
            nregistro: Registration number of the medicine.
            seccion: The section, for example ``"4.1"``; ``None`` or an empty
                string returns every section.
            formato: The format requested through the ``Accept`` header:
                ``JSON`` returns :class:`~aempsconn.models.SeccionModel`
                objects, ``HTML`` an HTML fragment and ``TEXT`` plain text.

        Returns:
            The sections (``JSON``) or the content as a string (``HTML`` or
            ``TEXT``; empty when CIMA has no content).

        Raises:
            QueryValidationError: If a value is not accepted. Nothing is sent.
        """
        require("nregistro", nregistro, _NREGISTRO_ACCEPTED)
        path = self._path("contenido", tipo_doc)
        (accept,) = _FORMATO("formato", formato)
        values = {"nregistro": nregistro, "seccion": None if seccion == "" else seccion}
        params = build_params(PARAMETERS, values)
        if accept == FormatoContenido.JSON:
            return self._sections(path, params)
        return self._get_text(path, params, accept=accept) or ""
