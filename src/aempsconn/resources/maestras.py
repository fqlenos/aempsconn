"""Resource of the ``maestras`` operation (master data catalogues)."""

from typing import overload

from aempsconn._validation import (
    Encoder,
    build_params,
    enum_param,
    flag_only_one,
    flag_only_zero,
    ident,
    positive_int,
    text,
)
from aempsconn.enums import Maestra
from aempsconn.exceptions import QueryValidationError
from aempsconn.http.pagination import PagedResult
from aempsconn.models.item import ItemModel
from aempsconn.query.maestras import MaestrasFilter
from aempsconn.resources.base import BaseModule, parse_object

__all__ = ["Maestras"]

PARAMETERS: dict[str, Encoder] = {
    "maestra": enum_param(Maestra),
    "nombre": text(),
    "Id": ident(),
    "codigo": text(),
    "estupefaciente": flag_only_one(),
    "psicotropo": flag_only_one(),
    "estuopsico": flag_only_one(),
    "enuso": flag_only_zero(),
    "pagina": positive_int(),
}
"""Documented parameters of ``maestras``, in the order they are sent."""

_MAESTRA_ACCEPTED = "a Maestra member or one of its codes (1, 3, 4, 6, 7, 11, 13, 14, 15, 16)"


class Maestras(BaseModule[MaestrasFilter, ItemModel]):
    """Master data catalogues: active ingredients, forms, laboratories, … (``GET maestras``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "maestras"

    def parse_result(self, data: object) -> ItemModel:
        """Parse one catalogue item of the result list."""
        return parse_object(ItemModel, data)

    @overload
    def get(self, filter: MaestrasFilter) -> PagedResult[ItemModel]: ...

    @overload
    def get(
        self,
        filter: None = None,
        *,
        maestra: Maestra | int,
        nombre: str | None = None,
        id: int | None = None,
        codigo: str | None = None,
        estupefaciente: bool | None = None,
        psicotropo: bool | None = None,
        estuopsico: bool | None = None,
        enuso: bool | None = None,
        pagina: int | None = None,
    ) -> PagedResult[ItemModel]: ...

    def get(
        self,
        filter: MaestrasFilter | None = None,
        *,
        maestra: Maestra | int | None = None,
        nombre: str | None = None,
        id: int | None = None,
        codigo: str | None = None,
        estupefaciente: bool | None = None,
        psicotropo: bool | None = None,
        estuopsico: bool | None = None,
        enuso: bool | None = None,
        pagina: int | None = None,
    ) -> PagedResult[ItemModel]:
        """List the items of one catalogue.

        Args:
            filter: A legacy :class:`~aempsconn.query.MaestrasFilter`, which
                must set ``maestra``; cannot be combined with keyword arguments.
            maestra: The catalogue (required), a :class:`~aempsconn.enums.Maestra`
                member or its code.
            nombre: Item name.
            id: Item identifier, sent with the documented spelling ``Id``.
            codigo: Item code.
            estupefaciente: ``True`` returns only narcotics; ``False`` sends nothing.
            psicotropo: ``True`` returns only psychotropics; ``False`` sends nothing.
            estuopsico: ``True`` returns only narcotics or psychotropics;
                ``False`` sends nothing.
            enuso: ``False`` (``enuso=0``) also returns the active ingredients
                not linked to any medicine; ``True`` sends nothing.
            pagina: Request only this page (>= 1).

        Returns:
            A lazy iterator over the catalogue items, in CIMA order.

        Raises:
            QueryValidationError: If ``maestra`` is missing, a value is not
                accepted, ``filter`` is not a ``MaestrasFilter``, or it is
                combined with keyword arguments. Nothing is sent.
        """
        values: dict[str, object] = {
            "maestra": maestra,
            "nombre": nombre,
            "Id": id,
            "codigo": codigo,
            "estupefaciente": estupefaciente,
            "psicotropo": psicotropo,
            "estuopsico": estuopsico,
            "enuso": enuso,
            "pagina": pagina,
        }
        self._check_filter(filter, MaestrasFilter)
        self._reject_mixed(filter, {("id" if key == "Id" else key): v for key, v in values.items()})
        params = filter.payload if filter is not None else build_params(PARAMETERS, values)
        if not any(key == "maestra" for key, _ in params):
            raise QueryValidationError("maestra is required", parameter="maestra", accepted=_MAESTRA_ACCEPTED)
        return self._paginate(self.endpoint, params, self.parse_result)
