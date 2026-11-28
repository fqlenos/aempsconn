"""Resource of the ``presentaciones`` operation (presentation search)."""

from aempsconn._validation import Encoder, build_params, flag01, flag_only_one, ident, positive_int, text
from aempsconn.http.pagination import PagedResult
from aempsconn.models.presentacion import PresentacionesModel
from aempsconn.query.presentaciones import PresentacionesFilter
from aempsconn.resources.base import PagedModule, parse_object

__all__ = ["Presentaciones"]

PARAMETERS: dict[str, Encoder] = {
    "cn": text(no_whitespace=True),
    "nregistro": text(no_whitespace=True),
    "vmp": ident(),
    "vmpp": ident(),
    "idpractiv1": ident(),
    "comerc": flag01(),
    "estupefaciente": flag_only_one(),
    "psicotropo": flag_only_one(),
    "estuopsico": flag_only_one(),
    "pagina": positive_int(),
}
"""Documented parameters of ``presentaciones``, in the order they are sent."""


class Presentaciones(PagedModule[PresentacionesFilter, PresentacionesModel]):
    """Search of medicine presentations (``GET presentaciones``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "presentaciones"

    def parse_result(self, data: object) -> PresentacionesModel:
        """Parse one presentation of the result list."""
        return parse_object(PresentacionesModel, data)

    def get(
        self,
        filter: PresentacionesFilter | None = None,
        *,
        cn: str | None = None,
        nregistro: str | None = None,
        vmp: int | str | None = None,
        vmpp: int | str | None = None,
        idpractiv1: int | str | None = None,
        comerc: bool | None = None,
        estupefaciente: bool | None = None,
        psicotropo: bool | None = None,
        estuopsico: bool | None = None,
        pagina: int | None = None,
    ) -> PagedResult[PresentacionesModel]:
        """Search presentations with keyword arguments or a legacy filter object.

        Args:
            filter: A legacy :class:`~aempsconn.query.PresentacionesFilter`;
                cannot be combined with keyword arguments.
            cn: National code.
            nregistro: Registration number of the medicine.
            vmp: Virtual medicinal product identifier (digits).
            vmpp: Virtual medicinal product pack identifier (digits).
            idpractiv1: Identifier of an active ingredient (digits).
            comerc: Marketed (sent as 1 or 0).
            estupefaciente: ``True`` returns only narcotics; ``False`` sends nothing.
            psicotropo: ``True`` returns only psychotropics; ``False`` sends nothing.
            estuopsico: ``True`` returns only narcotics or psychotropics;
                ``False`` sends nothing.
            pagina: Request only this page (>= 1).

        Returns:
            A lazy iterator over the matching presentations, in CIMA order.

        Raises:
            QueryValidationError: If a value is not accepted, ``filter`` is not
                a ``PresentacionesFilter``, or it is combined with keyword
                arguments. Nothing is sent.
        """
        values: dict[str, object] = {
            "cn": cn,
            "nregistro": nregistro,
            "vmp": vmp,
            "vmpp": vmpp,
            "idpractiv1": idpractiv1,
            "comerc": comerc,
            "estupefaciente": estupefaciente,
            "psicotropo": psicotropo,
            "estuopsico": estuopsico,
            "pagina": pagina,
        }
        self._check_filter(filter, PresentacionesFilter)
        self._reject_mixed(filter, values)
        if filter is not None:
            return super().get(filter)
        return self._paginate(self.endpoint, build_params(PARAMETERS, values), self.parse_result)
