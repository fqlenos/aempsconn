"""Resource of the ``vmpp`` operation (clinical descriptions, VMP/VMPP)."""

from typing import Literal, overload

from aempsconn._validation import Encoder, build_params, flag_only_one, ident, positive_int, text
from aempsconn.exceptions import QueryValidationError
from aempsconn.http.pagination import PagedResult
from aempsconn.models.descripcion_clinica import DescripcionClinicaModel
from aempsconn.models.vmp_arbol import VmpArbolModel
from aempsconn.query.vmpp import VmppArbolFilter, VmppFilter
from aempsconn.resources.base import PagedModule, parse_object

__all__ = ["Vmpp"]

PARAMETERS: dict[str, Encoder] = {
    "practiv1": text(),
    "idpractiv1": ident(),
    "dosis": text(),
    "forma": text(),
    "atc": text(),
    "nombre": text(),
    "modoArbol": flag_only_one(),
    "pagina": positive_int(),
}
"""Documented parameters of ``vmpp``, in the order they are sent."""

_TREE = ("modoArbol", "1")


class Vmpp(PagedModule[VmppFilter, DescripcionClinicaModel]):
    """Search of clinical descriptions, VMP and VMPP (``GET vmpp``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "vmpp"

    def parse_result(self, data: object) -> DescripcionClinicaModel:
        """Parse one clinical description of the result list."""
        return parse_object(DescripcionClinicaModel, data)

    def parse_tree(self, data: object) -> VmpArbolModel:
        """Parse one VMP of the tree view (``modoArbol``)."""
        return parse_object(VmpArbolModel, data)

    @overload
    def get(self, filter: VmppArbolFilter) -> PagedResult[VmpArbolModel]: ...

    @overload
    def get(
        self,
        filter: VmppFilter | None = None,
        *,
        practiv1: str | None = None,
        idpractiv1: int | str | None = None,
        dosis: str | None = None,
        forma: str | None = None,
        atc: str | None = None,
        nombre: str | None = None,
        modoArbol: Literal[False] | None = None,
        pagina: int | None = None,
    ) -> PagedResult[DescripcionClinicaModel]: ...

    @overload
    def get(
        self,
        filter: None = None,
        *,
        practiv1: str | None = None,
        idpractiv1: int | str | None = None,
        dosis: str | None = None,
        forma: str | None = None,
        atc: str | None = None,
        nombre: str | None = None,
        modoArbol: Literal[True],
        pagina: int | None = None,
    ) -> PagedResult[VmpArbolModel]: ...

    def get(
        self,
        filter: VmppFilter | VmppArbolFilter | None = None,
        *,
        practiv1: str | None = None,
        idpractiv1: int | str | None = None,
        dosis: str | None = None,
        forma: str | None = None,
        atc: str | None = None,
        nombre: str | None = None,
        modoArbol: bool | None = None,
        pagina: int | None = None,
    ) -> PagedResult[DescripcionClinicaModel] | PagedResult[VmpArbolModel]:
        """Search clinical descriptions with keyword arguments or a legacy filter object.

        Args:
            filter: A legacy :class:`~aempsconn.query.VmppFilter`, or the
                :class:`~aempsconn.query.VmppArbolFilter` returned by
                ``modo_arbol.equals(True)``, which yields
                :class:`~aempsconn.models.VmpArbolModel` items; cannot be
                combined with keyword arguments. A plain ``VmppFilter`` that
                holds ``modoArbol=1`` is rejected: pass the filter returned by
                ``modo_arbol.equals(True)`` instead.
            practiv1: Name of an active ingredient.
            idpractiv1: Identifier of an active ingredient (digits).
            dosis: Strength.
            forma: Pharmaceutical form.
            atc: ATC code or description.
            nombre: Name.
            modoArbol: ``True`` returns the VMP/VMPP tree (``modoArbol=1``) as
                :class:`~aempsconn.models.VmpArbolModel` items; ``False`` sends
                nothing.
            pagina: Request only this page (>= 1).

        Returns:
            A lazy iterator over the clinical descriptions (or the VMP tree),
            in CIMA order.

        Raises:
            QueryValidationError: If a value is not accepted, ``filter`` is
                neither a ``VmppFilter`` nor a ``VmppArbolFilter``, it is
                combined with keyword arguments, or a plain ``VmppFilter``
                requests the tree view. Nothing is sent.
        """
        values: dict[str, object] = {
            "practiv1": practiv1,
            "idpractiv1": idpractiv1,
            "dosis": dosis,
            "forma": forma,
            "atc": atc,
            "nombre": nombre,
            "modoArbol": modoArbol,
            "pagina": pagina,
        }
        self._check_filter(filter, (VmppFilter, VmppArbolFilter))
        self._reject_mixed(filter, values)
        params = filter.payload if filter is not None else build_params(PARAMETERS, values)
        if isinstance(filter, VmppArbolFilter) and _TREE not in params:
            raise QueryValidationError(
                "a VmppArbolFilter must send modoArbol=1",
                parameter="modoArbol",
                accepted="a VmppArbolFilter whose query holds modoArbol=1",
            )
        if isinstance(filter, VmppFilter) and _TREE in params:
            raise QueryValidationError(
                "this VmppFilter requests the tree view; pass the filter returned by "
                "modo_arbol.equals(True) (a VmppArbolFilter) instead",
                parameter="modoArbol",
                accepted="the VmppArbolFilter returned by modo_arbol.equals(True)",
            )
        if _TREE in params:
            return self._paginate(self.endpoint, params, self.parse_tree)
        return self._paginate(self.endpoint, params, self.parse_result)
