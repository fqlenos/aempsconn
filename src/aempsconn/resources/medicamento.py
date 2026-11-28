"""Resource of the ``medicamento`` operation (one medicine)."""

from collections.abc import Iterator
from typing import overload

from aempsconn._validation import Encoder, build_params, text
from aempsconn.exceptions import QueryValidationError
from aempsconn.models.medicamento import MedicamentoModel
from aempsconn.query.medicamento import MedicamentoFilter
from aempsconn.resources.base import ItemModule, parse_object

__all__ = ["Medicamento"]

PARAMETERS: dict[str, Encoder] = {
    "cn": text(no_whitespace=True),
    "nregistro": text(no_whitespace=True),
}
"""Documented parameters of ``medicamento``; exactly one is given."""


class Medicamento(ItemModule[MedicamentoFilter, MedicamentoModel]):
    """Detail of one medicine, by registration number or national code (``GET medicamento``)."""

    @property
    def endpoint(self) -> str:
        """The endpoint path, relative to the base URL."""
        return "medicamento"

    def parse_result(self, data: object) -> MedicamentoModel:
        """Parse the medicine object returned by CIMA."""
        return parse_object(MedicamentoModel, data)

    @overload
    def get(self, filter: MedicamentoFilter) -> Iterator[MedicamentoModel]: ...

    @overload
    def get(
        self, filter: None = None, *, nregistro: str | None = None, cn: str | None = None
    ) -> MedicamentoModel | None: ...

    def get(
        self,
        filter: MedicamentoFilter | None = None,
        *,
        nregistro: str | None = None,
        cn: str | None = None,
    ) -> Iterator[MedicamentoModel] | MedicamentoModel | None:
        """Look up one medicine.

        With keyword arguments, exactly one of ``nregistro`` and ``cn`` is
        required and the medicine (or ``None``) is returned. With a legacy
        filter object, an iterator that yields the medicine, or nothing, is
        returned as in 1.1.1.

        Args:
            filter: A legacy :class:`~aempsconn.query.MedicamentoFilter`;
                cannot be combined with keyword arguments.
            nregistro: Registration number of the medicine.
            cn: National code of one of its presentations.

        Returns:
            The medicine, or ``None`` when CIMA has no such medicine (HTTP 204).

        Raises:
            QueryValidationError: If neither or both of ``nregistro`` and
                ``cn`` are given, a value is not accepted, ``filter`` is not a
                ``MedicamentoFilter``, or it is combined with keyword
                arguments. Nothing is sent.
        """
        values: dict[str, object] = {"cn": cn, "nregistro": nregistro}
        self._check_filter(filter, MedicamentoFilter)
        self._reject_mixed(filter, values)
        if filter is not None:
            return super().get(filter)
        if (cn is None) == (nregistro is None):
            raise QueryValidationError(
                "exactly one of nregistro and cn is required",
                parameter="nregistro",
                accepted="nregistro or cn, not both",
            )
        return self._get_item(self.endpoint, build_params(PARAMETERS, values), self.parse_result)
