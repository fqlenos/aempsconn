"""Resource of the ``registroCambios`` operation (changes to the medicine registry)."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import overload

from aempsconn._validation import Encoder, build_params, fecha_ddmmyyyy, positive_int, repeatable, text
from aempsconn.exceptions import QueryValidationError
from aempsconn.http.pagination import PagedResult
from aempsconn.models.registro_cambios import RegistroCambiosModel
from aempsconn.query.registro_cambios import RegistroCambiosFilter
from aempsconn.resources.base import BaseModule, parse_object

__all__ = ["RegistroCambios"]

PARAMETERS: dict[str, Encoder] = {
    "fecha": fecha_ddmmyyyy(),
    "nregistro": repeatable(text(no_whitespace=True)),
    "pagina": positive_int(),
}
"""Documented parameters of ``registroCambios``, in the order they are sent."""


class RegistroCambios(BaseModule[RegistroCambiosFilter, RegistroCambiosModel]):
    """Changes to the medicine registry since a date (``GET registroCambios``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "registroCambios"

    def parse_result(self, data: object) -> RegistroCambiosModel:
        """Parse one change of the result list."""
        return parse_object(RegistroCambiosModel, data)

    @overload
    def get(self, filter: RegistroCambiosFilter) -> PagedResult[RegistroCambiosModel]: ...

    @overload
    def get(
        self,
        filter: None = None,
        *,
        fecha: date | datetime | str,
        nregistro: str | Sequence[str] | None = None,
        pagina: int | None = None,
    ) -> PagedResult[RegistroCambiosModel]: ...

    def get(
        self,
        filter: RegistroCambiosFilter | None = None,
        *,
        fecha: date | datetime | str | None = None,
        nregistro: str | Sequence[str] | None = None,
        pagina: int | None = None,
    ) -> PagedResult[RegistroCambiosModel]:
        """List the changes made since a date.

        Args:
            filter: A legacy :class:`~aempsconn.query.RegistroCambiosFilter`,
                which must set ``fecha``; cannot be combined with keyword
                arguments.
            fecha: The start date (required): a ``date``, a ``datetime`` or a
                ``dd/mm/yyyy`` string. It is sent as ``dd/mm/yyyy``.
            nregistro: One registration number or several; each one is sent
                as its own ``nregistro`` parameter.
            pagina: Request only this page (>= 1).

        Returns:
            A lazy iterator over the changes, in CIMA order.

        Raises:
            QueryValidationError: If ``fecha`` is missing, a value is not
                accepted, ``filter`` is not a ``RegistroCambiosFilter``, or it
                is combined with keyword arguments. Nothing is sent.
        """
        values: dict[str, object] = {"fecha": fecha, "nregistro": nregistro, "pagina": pagina}
        self._check_filter(filter, RegistroCambiosFilter)
        self._reject_mixed(filter, values)
        params = filter.payload if filter is not None else build_params(PARAMETERS, values)
        if not any(key == "fecha" for key, _ in params):
            raise QueryValidationError(
                "fecha is required",
                parameter="fecha",
                accepted="a date, a datetime or a dd/mm/yyyy string",
            )
        return self._paginate(self.endpoint, params, self.parse_result)
