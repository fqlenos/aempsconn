"""Resource of the ``medicamentos`` operation (medicine search)."""

from aempsconn._validation import (
    Encoder,
    build_params,
    enum_param,
    flag01,
    flag_only_one,
    ident,
    positive_int,
    text,
)
from aempsconn.enums import Sust
from aempsconn.http.pagination import PagedResult
from aempsconn.models.medicamento import MedicamentosModel
from aempsconn.query.medicamentos import MedicamentosFilter
from aempsconn.resources.base import PagedModule, parse_object

__all__ = ["Medicamentos"]

PARAMETERS: dict[str, Encoder] = {
    "nombre": text(),
    "laboratorio": text(),
    "practiv1": text(),
    "practiv2": text(),
    "idpractiv1": ident(),
    "idpractiv2": ident(),
    "cn": text(no_whitespace=True),
    "atc": text(),
    "nregistro": text(no_whitespace=True),
    "npactiv": positive_int(),
    "triangulo": flag01(),
    "huerfano": flag01(),
    "biosimilar": flag01(),
    "sust": enum_param(Sust),
    "vmp": ident(),
    "comerc": flag01(),
    "autorizados": flag01(),
    "receta": flag01(),
    "estupefaciente": flag_only_one(),
    "psicotropo": flag_only_one(),
    "estuopsico": flag_only_one(),
    "pagina": positive_int(),
}
"""Documented parameters of ``medicamentos``, in the order they are sent."""


class Medicamentos(PagedModule[MedicamentosFilter, MedicamentosModel]):
    """Search of medicines (``GET medicamentos``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "medicamentos"

    def parse_result(self, data: object) -> MedicamentosModel:
        """Parse one medicine of the result list."""
        return parse_object(MedicamentosModel, data)

    def get(
        self,
        filter: MedicamentosFilter | None = None,
        *,
        nombre: str | None = None,
        laboratorio: str | None = None,
        practiv1: str | None = None,
        practiv2: str | None = None,
        idpractiv1: int | str | None = None,
        idpractiv2: int | str | None = None,
        cn: str | None = None,
        atc: str | None = None,
        nregistro: str | None = None,
        npactiv: int | None = None,
        triangulo: bool | None = None,
        huerfano: bool | None = None,
        biosimilar: bool | None = None,
        sust: Sust | int | None = None,
        vmp: int | str | None = None,
        comerc: bool | None = None,
        autorizados: bool | None = None,
        receta: bool | None = None,
        estupefaciente: bool | None = None,
        psicotropo: bool | None = None,
        estuopsico: bool | None = None,
        pagina: int | None = None,
    ) -> PagedResult[MedicamentosModel]:
        """Search medicines with keyword arguments or a legacy filter object.

        Every argument is optional, and the arguments are combined. Text
        values are sent verbatim, so the CIMA ``*`` wildcard can be used (for
        example ``nombre="metfor*"``).

        Args:
            filter: A legacy :class:`~aempsconn.query.MedicamentosFilter`;
                cannot be combined with keyword arguments.
            nombre: Medicine name.
            laboratorio: Marketing authorisation holder or marketing laboratory.
            practiv1: Name of an active ingredient.
            practiv2: Name of a second active ingredient.
            idpractiv1: Identifier of an active ingredient (digits).
            idpractiv2: Identifier of a second active ingredient (digits).
            cn: National code of a presentation.
            atc: ATC code or description.
            nregistro: Registration number.
            npactiv: Number of active ingredients (>= 1).
            triangulo: Black triangle, additional monitoring (sent as 1 or 0).
            huerfano: Orphan medicine (1 or 0).
            biosimilar: Biosimilar (1 or 0).
            sust: Special medicine type (:class:`~aempsconn.enums.Sust`, 1 to 5).
            vmp: Virtual medicinal product identifier (digits).
            comerc: Marketed (1 or 0).
            autorizados: Authorised (1 or 0).
            receta: Needs a prescription (1 or 0).
            estupefaciente: ``True`` returns only narcotics; ``False`` sends nothing.
            psicotropo: ``True`` returns only psychotropics; ``False`` sends nothing.
            estuopsico: ``True`` returns only narcotics or psychotropics;
                ``False`` sends nothing.
            pagina: Request only this page (>= 1); by default every page is
                requested as the result is iterated.

        Returns:
            A lazy iterator over the matching medicines, in CIMA order, with
            page access and the total.

        Raises:
            QueryValidationError: If a value is not accepted, ``filter`` is not
                a ``MedicamentosFilter``, or it is combined with keyword
                arguments. Nothing is sent.
        """
        values: dict[str, object] = {
            "nombre": nombre,
            "laboratorio": laboratorio,
            "practiv1": practiv1,
            "practiv2": practiv2,
            "idpractiv1": idpractiv1,
            "idpractiv2": idpractiv2,
            "cn": cn,
            "atc": atc,
            "nregistro": nregistro,
            "npactiv": npactiv,
            "triangulo": triangulo,
            "huerfano": huerfano,
            "biosimilar": biosimilar,
            "sust": sust,
            "vmp": vmp,
            "comerc": comerc,
            "autorizados": autorizados,
            "receta": receta,
            "estupefaciente": estupefaciente,
            "psicotropo": psicotropo,
            "estuopsico": estuopsico,
            "pagina": pagina,
        }
        self._check_filter(filter, MedicamentosFilter)
        self._reject_mixed(filter, values)
        if filter is not None:
            return super().get(filter)
        return self._paginate(self.endpoint, build_params(PARAMETERS, values), self.parse_result)
