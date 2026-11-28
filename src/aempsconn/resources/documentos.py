"""Resource of the HTML technical sheets and leaflets (``dochtml``)."""

from aempsconn._validation import path_segment, require, section_path
from aempsconn.resources.base import Resource

__all__ = ["DocumentosHtml"]

_HTML = "text/html"


class DocumentosHtml(Resource):
    """Technical sheets and leaflets as HTML documents, complete or by section.

    The documents are served from ``documents_url`` (by default
    ``https://cima.aemps.es/cima/dochtml``), not from the REST base URL.
    """

    def _document(self, kind: str, name: str, nregistro: str, seccion: str | None) -> str:
        require("nregistro", nregistro)
        parts = [kind, path_segment("nregistro", nregistro)]
        if seccion is not None:
            parts.append(section_path("seccion", seccion))
        parts.append(name)
        return self._get_text("/".join(parts), accept=_HTML, base="documents") or ""

    def ficha_tecnica(self, nregistro: str, seccion: str | None = None) -> str:
        """Return the technical sheet of a medicine as HTML.

        Args:
            nregistro: Registration number of the medicine.
            seccion: Only this section, for example ``"4.1"``; by default the
                complete document.

        Returns:
            The HTML document (empty when CIMA has no content).

        Raises:
            QueryValidationError: If a value is not accepted. Nothing is sent.
            ConfigurationError: If no ``documents_url`` is configured for a
                custom base URL.
        """
        return self._document("ft", "FichaTecnica.html", nregistro, seccion)

    def prospecto(self, nregistro: str, seccion: str | None = None) -> str:
        """Return the leaflet of a medicine as HTML.

        Args:
            nregistro: Registration number of the medicine.
            seccion: Only this section, for example ``"1"``; by default the
                complete document.

        Returns:
            The HTML document (empty when CIMA has no content).

        Raises:
            QueryValidationError: If a value is not accepted. Nothing is sent.
            ConfigurationError: If no ``documents_url`` is configured for a
                custom base URL.
        """
        return self._document("p", "Prospecto.html", nregistro, seccion)
