"""Resource of the ``buscarEnFichaTecnica`` operation (technical sheet text search)."""

from collections.abc import Sequence

from aempsconn._validation import Encoder, build_params, positive_int
from aempsconn.exceptions import QueryValidationError
from aempsconn.http.pagination import PagedResult
from aempsconn.models.medicamento import MedicamentosModel
from aempsconn.query.ficha_tecnica import CriterioFichaTecnica
from aempsconn.resources.base import Resource, parse_object

__all__ = ["BuscarEnFichaTecnica"]

PARAMETERS: dict[str, Encoder] = {"pagina": positive_int()}
"""Query parameters of ``buscarEnFichaTecnica``; the criteria go in the body."""


class BuscarEnFichaTecnica(Resource):
    """Search of medicines by the text of their technical sheet (``POST buscarEnFichaTecnica``).

    The search only reads data, so it is retried like a ``GET``.
    """

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "buscarEnFichaTecnica"

    def parse_result(self, data: object) -> MedicamentosModel:
        """Parse one medicine of the result list."""
        return parse_object(MedicamentosModel, data)

    def get(
        self, criterios: Sequence[CriterioFichaTecnica], *, pagina: int | None = None
    ) -> PagedResult[MedicamentosModel]:
        """Search medicines whose technical sheet matches every criterion.

        Args:
            criterios: At least one criterion; all of them must match.
            pagina: Request only this page (>= 1); by default every page is
                requested as the result is iterated.

        Returns:
            A lazy iterator over the matching medicines, in CIMA order, with
            page access and the total.

        Raises:
            QueryValidationError: If no criterion is given, an item is not a
                :class:`~aempsconn.query.CriterioFichaTecnica`, or ``pagina`` is
                not accepted. Nothing is sent.
        """
        accepted = "a non-empty sequence of CriterioFichaTecnica"
        if isinstance(criterios, str | bytes) or not isinstance(criterios, Sequence):
            raise QueryValidationError("criterios must be a sequence", parameter="criterios", accepted=accepted)
        if not criterios:
            raise QueryValidationError("at least one criterion is required", parameter="criterios", accepted=accepted)
        if not all(isinstance(criterio, CriterioFichaTecnica) for criterio in criterios):
            raise QueryValidationError(
                "every criterion must be a CriterioFichaTecnica",
                parameter="criterios",
                accepted=accepted,
            )
        body = [criterio.to_json() for criterio in criterios]
        return self._paginate(
            self.endpoint,
            build_params(PARAMETERS, {"pagina": pagina}),
            self.parse_result,
            method="POST",
            json=body,
            idempotent=True,
        )
