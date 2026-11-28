"""Resource of the ``psuministro`` operations (supply problems)."""

from aempsconn._validation import Encoder, build_params, path_segment, positive_int
from aempsconn.http.pagination import PagedResult
from aempsconn.models.problema_suministro import ProblemaSuministroModel
from aempsconn.resources.base import Resource, parse_object

__all__ = ["ProblemasSuministro"]

PARAMETERS: dict[str, Encoder] = {"pagina": positive_int()}
"""Documented query parameters of ``psuministro``."""


class ProblemasSuministro(Resource):
    """Supply problems: all current ones, or those of one presentation (``GET psuministro``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "psuministro"

    def parse_result(self, data: object) -> ProblemaSuministroModel:
        """Parse one supply problem of the result list."""
        return parse_object(ProblemaSuministroModel, data)

    def get(self, *, cn: str | None = None, pagina: int | None = None) -> PagedResult[ProblemaSuministroModel]:
        """List supply problems.

        Args:
            cn: National code of a presentation (``psuministro/{cn}``); by
                default every current supply problem is listed.
            pagina: Request only this page (>= 1).

        Returns:
            A lazy iterator over the supply problems, in CIMA order (empty when
            the presentation has none).

        Raises:
            QueryValidationError: If a value is not accepted. Nothing is sent.
        """
        params = build_params(PARAMETERS, {"pagina": pagina})
        path = self.endpoint if cn is None else f"{self.endpoint}/{path_segment('cn', cn)}"
        return self._paginate(path, params, self.parse_result)
